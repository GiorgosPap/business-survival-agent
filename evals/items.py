"""One eval item is one real past Opening, asked as a prediction. Its outcome is the ground truth (#31)."""

import csv
import random
from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import date
from pathlib import Path
from types import MappingProxyType
from typing import Literal

from pydantic import BaseModel

DATASETS_DIR = Path(__file__).parent / "datasets"
SEED = 31

_SPOKEN: Mapping[str, str] = MappingProxyType(
    {
        "cafes": "café",
        "restaurants": "restaurant",
        "convenience": "convenience store",
        "phones": "phone shop",
        "clothing": "clothing shop",
        "personal_care": "personal care business",
        "fitness": "gym",
        "furniture_home": "furniture or home goods shop",
        "neighbourhood_services": "neighbourhood services business",
        "general_merchandise": "general merchandise shop",
    }
)


class EvalItem(BaseModel):
    business_id: str
    category: str
    opening_date: date
    h3_cell: str
    outcome: Literal[0, 1]

    @property
    def question(self) -> str:
        return f"Will a {_SPOKEN[self.category]} at {self.h3_cell} opening {self.opening_date:%Y-%m} survive?"


def _sample(openings: list[EvalItem], size: int, name: str) -> list[EvalItem]:
    """Random within each Walk-in Category, in proportion to its size; the largest remainders fill the set."""
    if len(openings) < size:
        raise ValueError(f"{name} needs {size} Openings; there are {len(openings)}")
    by_category = defaultdict(list)
    for item in openings:
        by_category[item.category].append(item)
    quotas = {category: size * len(items) / len(openings) for category, items in by_category.items()}
    counts = {category: int(quota) for category, quota in quotas.items()}
    by_remainder = sorted(quotas, key=lambda c: (counts[c] - quotas[c], c))
    for category in by_remainder[: size - sum(counts.values())]:
        counts[category] += 1
    rng = random.Random(f"{SEED}-{name}")
    return _ordered(i for category in sorted(by_category) for i in rng.sample(by_category[category], counts[category]))


def _ordered(items: Iterable[EvalItem]) -> list[EvalItem]:
    return sorted(items, key=lambda item: item.business_id)


def eval_sets(openings: Iterable[EvalItem]) -> dict[str, list[EvalItem]]:
    """The three fixed sets. The same Openings give the same sets, in whatever order they come."""
    openings = _ordered(openings)
    in_2022, in_2023 = ([o for o in openings if o.opening_date.year == year] for year in (2022, 2023))
    return {
        "dev-50": _sample(in_2022, 50, "dev-50"),
        "val-500": _sample(in_2023, 500, "val-500"),
        "test-2023": in_2023,
    }


def write_items(path: Path, items: Iterable[EvalItem]) -> None:
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, EvalItem.model_fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(item.model_dump(mode="json") for item in items)


def read_items(path: Path) -> list[EvalItem]:
    with path.open(newline="") as f:
        return [EvalItem.model_validate({**row, "outcome": int(row["outcome"])}) for row in csv.DictReader(f)]
