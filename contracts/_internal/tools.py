from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

CONTRACT_VERSION = "1.2.0"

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

LicenceStatus = Literal["active", "ended"]


class UiPart(BaseModel):
    """Base for `ui` models: an unknown key is an error, as in the closed TS types."""

    model_config = ConfigDict(extra="forbid")


class ResolveLocationArgs(BaseModel):
    # The Census Geocoder answers HTTP 400 for an empty address or one over 100 characters.
    address: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class CommunityArea(BaseModel):
    id: int
    name: str


class LocationUi(UiPart):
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
    name_or_number: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


ResolveAreaResult = CommunityArea


class FindBusinessArgs(BaseModel):
    name_query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    community_area: int | None = Field(None, ge=1, le=77)


class BusinessCandidate(BaseModel):
    business_id: str
    category: str = Field(
        description="A Walk-in Category ID, or the Business's own activity when it is in none of them"
    )
    address: str
    location: H3
    status_on_as_of: LicenceStatus


class BusinessUi(UiPart):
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


class ScoreOpeningsUi(UiPart):
    """One exact pin per scored opening, in the order of `openings`."""

    sites: list[LocationUi]


class ScoreOpeningsResult(BaseModel):
    """A `score_openings` result; the harness splits `ui` off before the LLM sees it."""

    openings: list[ScoredPlannedOpening]
    too_close_to_call: list[tuple[int, int]]
    model_version: str
    calibration_year: int
    ui: ScoreOpeningsUi | None = None


class ScanAreaArgs(BaseModel):
    community_area_id: int = Field(ge=1, le=77)
    category: str


class HighlightedCell(BaseModel):
    cell: H3
    p: float
    interval: tuple[float, float]


class GridCell(UiPart):
    cell: H3
    p: float


class ScanAreaUi(UiPart):
    """The full scored grid, for the heat map: the LLM sees only `highlighted`."""

    grid: list[GridCell]


class ScanAreaResult(BaseModel):
    category_average: CategoryAverage
    scored: int
    skipped: int
    area_low_confidence: bool
    highlighted_total: int
    highlighted: list[HighlightedCell] = Field(description="at most 10, best p0 first")
    ui: ScanAreaUi | None = None


Month = Annotated[str, Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]


class GetNeighbourhoodArgs(BaseModel):
    location: H3
    category: str


class NeighbourhoodFeatures(BaseModel):
    """B2+N's 15 Neighbour features, named as in the Features spec (#33) so a driver or claim resolves to them.

    Rings are 150, 400 and 800 m from the exact point. `past_survival_<r>` is blank under 5 eligible past Openings.
    """

    density_150: int = Field(ge=0, description="all Neighbours")
    density_400: int = Field(ge=0)
    density_800: int = Field(ge=0)
    competition_150: int = Field(ge=0, description="walk-in Neighbours in the same Walk-in Category")
    competition_400: int = Field(ge=0)
    competition_800: int = Field(ge=0)
    churn_150: int = Field(ge=0, description="walk-in Exits + Lapses recorded in the 12 months before the As-of Date")
    churn_400: int = Field(ge=0)
    churn_800: int = Field(ge=0)
    past_survival_150: float | None = Field(ge=0, le=1, description="Survival share of past walk-in Openings")
    past_survival_400: float | None = Field(ge=0, le=1)
    past_survival_800: float | None = Field(ge=0, le=1)
    neighbour_age_150: float | None = Field(ge=0, description="median years (1 dp) since each Neighbour's Opening")
    neighbour_age_400: float | None = Field(ge=0)
    neighbour_age_800: float | None = Field(ge=0)


class SameCategoryNeighbour(BaseModel):
    business_id: str
    distance_m: float = Field(ge=0)
    status_on_as_of: LicenceStatus
    opening_month: Month


class NamedPin(LocationUi):
    name: str


class NeighbourPin(NamedPin):
    business_id: str
    status_on_as_of: LicenceStatus


class NeighbourhoodUi(UiPart):
    """Map pins: the same-category Neighbours of the LLM part, and recent Exits within 800 m."""

    same_category_neighbours: list[NeighbourPin] = Field(max_length=10)
    recent_exits: list[NamedPin]


class GetNeighbourhoodResult(BaseModel):
    """A `get_neighbourhood` result; the harness splits `ui` off before the LLM sees it."""

    features: NeighbourhoodFeatures
    same_category_neighbours: list[SameCategoryNeighbour] = Field(max_length=10, description="nearest first")
    ui: NeighbourhoodUi | None = None


class GetBusynessArgs(BaseModel):
    location: H3


class BusynessWindow(BaseModel):
    """The trailing 12 months of Busyness data visible on the As-of Date."""

    from_month: Month
    to_month: Month


class RideshareBusyness(BaseModel):
    dropoffs_per_km2_per_month: float | None = Field(ge=0, description="for the location's 2010 Tract")
    city_relative: float | None = Field(ge=0, description="`busy_rideshare`: 1.0 = the city average, to 2 dp")
    fallback: Literal["community_area"] | None = Field(
        None, description="set when the Tract is masked and the figures are its community area's"
    )


class CtaBusyness(BaseModel):
    stations: int = Field(ge=0, description="CTA stations within 800 m")
    daily_entries: float | None = Field(ge=0)
    city_relative: float | None = Field(ge=0, description="`busy_cta`: 1.0 = the city mean per station, to 2 dp")
    nearest_m: float | None = Field(ge=0, description="`busy_cta_nearest_m`")


class DivvyBusyness(BaseModel):
    docks: int = Field(ge=0, description="Divvy docks within 400 m")
    arrivals_per_month: float | None = Field(ge=0)
    city_relative: float | None = Field(ge=0, description="`busy_divvy`: 1.0 = the city mean per dock, to 2 dp")


class BusynessUi(UiPart):
    """Map pins for each CTA station and Divvy dock counted."""

    cta_stations: list[NamedPin]
    divvy_docks: list[NamedPin]


class GetBusynessResult(BaseModel):
    """A `get_busyness` result, from `busyness_as_of`; blank figures mean no data in the window."""

    window: BusynessWindow
    rideshare: RideshareBusyness
    cta: CtaBusyness
    divvy: DivvyBusyness
    ui: BusynessUi | None = None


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


class StreetTotals(BaseModel):
    openings: int
    exits: int
    lapses: int


class StreetHistoryResult(BaseModel):
    by_year: list[YearCounts]
    totals: StreetTotals = Field(description="over every year in by_year, so the LLM never has to add")
    active_on_as_of: int
    recent_exits: list[dict] = Field(description="at most 20")


DESCRIPTIONS_DIR = Path(__file__).parents[1] / "descriptions"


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
            description_version=2,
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
            name="get_neighbourhood",
            description_version=1,
            args=GetNeighbourhoodArgs,
            result=GetNeighbourhoodResult,
        ),
        ToolSpec(
            name="get_busyness",
            description_version=1,
            args=GetBusynessArgs,
            result=GetBusynessResult,
        ),
        ToolSpec(
            name="street_history",
            description_version=3,
            args=StreetHistoryArgs,
            result=StreetHistoryResult,
        ),
    )
}
