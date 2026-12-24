"""The owner's blind labels, one row per Run."""

import csv
from pathlib import Path

from pydantic import BaseModel

LABELS_FILE = Path(__file__).parent / "labels.csv"


class Label(BaseModel):
    run_id: str
    grounded: bool
    consistent: bool


def read_labels(path: Path = LABELS_FILE) -> list[Label]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return [Label.model_validate(row) for row in csv.DictReader(f)]


def add_label(label: Label, path: Path = LABELS_FILE) -> None:
    new = not path.exists()
    with path.open("a", newline="") as f:
        writer = csv.DictWriter(f, Label.model_fields, lineterminator="\n")
        if new:
            writer.writeheader()
        writer.writerow(label.model_dump())
