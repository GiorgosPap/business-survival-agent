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


class Opening(BaseModel):
    location: H3
    category: str


class ScoreOpeningsArgs(BaseModel):
    openings: list[Opening] = Field(min_length=1, max_length=4)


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


class ScoredOpening(BaseModel):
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

    openings: list[ScoredOpening]
    too_close_to_call: list[tuple[int, int]]
    model_version: str
    calibration_year: int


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
    )
}
