from dataclasses import dataclass
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

CONTRACT_VERSION = "1.0.0"

H3_PATTERN = r"^[0-9a-f]{15}$"
H3 = Annotated[str, Field(pattern=H3_PATTERN)]


class ResolveLocationArgs(BaseModel):
    address: str


class CommunityArea(BaseModel):
    id: int
    name: str


class ResolveLocationResult(BaseModel):
    location: H3
    matched_address: str
    tract_2010: str
    community_area: CommunityArea


class PlannedOpening(BaseModel):
    location: H3
    category: str


class ScoreOpeningsArgs(BaseModel):
    openings: list[PlannedOpening] = Field(min_length=1, max_length=4)


class CategoryAverage(BaseModel):
    value: float
    range: tuple[float, float]


class Driver(BaseModel):
    feature: str
    value: float | int | str | bool
    direction: Literal["up", "down"]


class Matched(BaseModel):
    feature: str
    value: Any
    query_value: Any


class Lookalike(BaseModel):
    business_id: str
    rank: int
    distance_m: float
    opening_month: str
    community_area: int | str
    outcome: Literal["survival", "closure", "lapse"]
    matched: list[Matched]


class LookalikeVote(BaseModel):
    survived: int
    of: int
    share: float


class LookalikesBlock(BaseModel):
    results: list[Lookalike] = []
    vote: LookalikeVote | None = None
    error: Literal["NO_MATCH", "INTERNAL"] | None = None


class ScoredPlannedOpening(BaseModel):
    location: H3
    category: str
    p: float
    interval: tuple[float, float]
    category_average: CategoryAverage
    low_confidence: list[Literal["near_category_average", "weak_category_model", "little_evidence"]]
    drivers: list[Driver]
    seen_in_training: bool
    lookalikes: LookalikesBlock


class ScoreOpeningsResult(BaseModel):
    """The LLM part of a `score_openings` result; the `ui` part is split off by the harness."""

    openings: list[ScoredPlannedOpening]
    too_close_to_call: list[tuple[int, int]]
    model_version: str
    calibration_year: int


class ScanAreaArgs(BaseModel):
    community_area_id: int = Field(ge=1, le=77)
    category: str


class HighlightedCell(BaseModel):
    cell: H3
    p: float
    interval: tuple[float, float]


class ScanAreaResult(BaseModel):
    category_average: CategoryAverage
    scored: int
    skipped: int
    area_low_confidence: bool
    highlighted_total: int
    highlighted: list[HighlightedCell] = Field(description="at most 10, best p0 first")


class StreetHistoryArgs(BaseModel):
    street: str
    from_number: int
    to_number: int
    category: str | None = None
    years: int = Field(5, ge=1, le=10)


class YearCounts(BaseModel):
    year: int
    openings: int
    exits: int
    lapses: int


class StreetHistoryResult(BaseModel):
    by_year: list[YearCounts]
    active_on_as_of: int
    recent_exits: list[dict] = Field(description="at most 20")


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    args: type[BaseModel]
    result: type[BaseModel]


TOOLS: dict[str, ToolSpec] = {
    spec.name: spec
    for spec in (
        ToolSpec(
            name="resolve_location",
            description="Turn a Chicago street address into its H3 location, census tract and Community Area.",
            args=ResolveLocationArgs,
            result=ResolveLocationResult,
        ),
        ToolSpec(
            name="score_openings",
            description=(
                "Score 1 to 4 Planned Openings. Each opening is an H3 location and a Walk-in Category. "
                "Returns the Survival Probability p, its interval, the Category Average, drivers and Lookalikes."
            ),
            args=ScoreOpeningsArgs,
            result=ScoreOpeningsResult,
        ),
        ToolSpec(
            name="scan_area",
            description=(
                "Score every cell of one Community Area for a Walk-in Category. "
                "Returns counts, the Category Average and up to 10 highlighted cells, best first."
            ),
            args=ScanAreaArgs,
            result=ScanAreaResult,
        ),
        ToolSpec(
            name="street_history",
            description=(
                "Count Openings, Exits and lapses per year on one street between two house numbers, "
                "optionally for one Walk-in Category, plus the businesses active on the as-of date."
            ),
            args=StreetHistoryArgs,
            result=StreetHistoryResult,
        ),
    )
}
