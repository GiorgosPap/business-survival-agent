from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

CONTRACT_VERSION = "1.0.0"

H3_PATTERN = r"^[0-9a-f]{15}$"
H3 = Annotated[str, Field(pattern=H3_PATTERN)]

WALK_IN_CATEGORIES: tuple[str, ...] = (
    "cafes",
    "restaurants",
    "convenience",
    "phones",
    "clothing",
    "personal_care",
    "fitness",
    "furniture_home",
    "neighbourhood_services",
    "general_merchandise",
)

WalkInCategory = Literal[*WALK_IN_CATEGORIES]


class ResolveLocationArgs(BaseModel):
    address: str


class CommunityArea(BaseModel):
    id: int
    name: str


class LocationUi(BaseModel):
    """The exact pin, for the map only: the LLM sees the H3 cell instead."""

    lat: float
    lng: float


class ResolveLocationResult(BaseModel):
    location: H3
    matched_address: str
    tract_2010: str
    community_area: CommunityArea
    ui: LocationUi | None = None


class ResolveAreaArgs(BaseModel):
    name_or_number: str


ResolveAreaResult = CommunityArea


class FindBusinessArgs(BaseModel):
    name_query: str
    community_area: int | None = Field(None, ge=1, le=77)


class BusinessCandidate(BaseModel):
    business_id: str
    category: str = Field(
        description="A Walk-in Category ID, or the Business's own activity when it is in none of them"
    )
    address: str
    location: H3
    status_on_as_of: Literal["active", "ended"]


class BusinessUi(BaseModel):
    """The trading name, for the UI only: names never reach the LLM (#28)."""

    name: str


class FindBusinessResult(BusinessCandidate):
    """A single, unambiguous name match. Several or no fits come back as `AMBIGUOUS_MATCH`/`NO_MATCH` instead."""

    ui: BusinessUi | None = None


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


DESCRIPTIONS_DIR = Path(__file__).parent / "descriptions"


@dataclass(frozen=True)
class ToolSpec:
    """`description` is read from `descriptions/<name>.v<description_version>.txt` (#28): a wording change is a new file and a version bump."""

    name: str
    description_version: int
    args: type[BaseModel]
    result: type[BaseModel]
    description: str = field(init=False)

    def __post_init__(self) -> None:
        path = DESCRIPTIONS_DIR / f"{self.name}.v{self.description_version}.txt"
        object.__setattr__(self, "description", path.read_text().strip())


TOOLS: dict[str, ToolSpec] = {
    spec.name: spec
    for spec in (
        ToolSpec(
            name="resolve_location",
            description_version=1,
            args=ResolveLocationArgs,
            result=ResolveLocationResult,
        ),
        ToolSpec(
            name="resolve_area",
            description_version=1,
            args=ResolveAreaArgs,
            result=ResolveAreaResult,
        ),
        ToolSpec(
            name="find_business",
            description_version=1,
            args=FindBusinessArgs,
            result=FindBusinessResult,
        ),
        ToolSpec(
            name="score_openings",
            description_version=1,
            args=ScoreOpeningsArgs,
            result=ScoreOpeningsResult,
        ),
        ToolSpec(
            name="scan_area",
            description_version=1,
            args=ScanAreaArgs,
            result=ScanAreaResult,
        ),
        ToolSpec(
            name="street_history",
            description_version=2,
            args=StreetHistoryArgs,
            result=StreetHistoryResult,
        ),
    )
}
