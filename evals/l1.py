"""The L1 ablation: can the agent's LLM forecast as well as B2+N from the same features, with no tools (#31)?"""

import hashlib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, Field

from contracts import NeighbourhoodFeatures
from evals.items import EvalItem
from harness import ask_json

FEATURES_FILE = Path("data/out/features.parquet")

# An explicit list, because the file also holds the label. The names are those of #33.
FEATURES = (
    *NeighbourhoodFeatures.model_fields,
    "busy_rideshare", "busy_cta", "busy_cta_nearest_m", "busy_divvy", "acs_income", "acs_pop_density",
)  # fmt: skip

PROMPT = """\
Forecast whether a new walk-in business in Chicago will survive: its first licence term is renewed without a break.

Category: {category}
Opening month: {month}
Share of this category's 2022 openings that survived: {category_average:.2f}

What was known about the location on the opening date. A name that ends in 150, 400 or 800 describes the businesses \
within that many metres. "busy_" values are relative to the city average, which is 1.0, except busy_cta_nearest_m, the \
metres to the nearest train station.
{features}

Reply with the probability of survival, "p", from 0.0 to 1.0."""

L1_PROMPT_HASHES = {"l1": hashlib.sha256(PROMPT.encode()).hexdigest()[:8]}


class Forecast(BaseModel):
    p: float = Field(ge=0, le=1)


def _blank(value: Any) -> bool:
    return value is None or value != value  # NaN, which is how pandas writes a blank number


async def forecast(
    model: BaseChatModel, item: EvalItem, category_average: float, features: Mapping[str, Any]
) -> float | None:
    """None when the reply is not a probability, which the report counts."""
    lines = (f"- {name}: {'unknown' if _blank(features[name]) else features[name]}" for name in FEATURES)
    prompt = PROMPT.format(
        category=item.category,
        month=f"{item.opening_date:%Y-%m}",
        category_average=category_average,
        features="\n".join(lines),
    )
    reply = await ask_json(model, Forecast, prompt)
    return reply and reply.p


def load_features(path: Path = FEATURES_FILE) -> dict[str, dict[str, Any]]:
    import pyarrow.parquet as pq

    rows = pq.read_table(path, columns=["business_id", *FEATURES]).to_pylist()
    return {row.pop("business_id"): row for row in rows}
