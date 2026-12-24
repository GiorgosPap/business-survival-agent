"""Draws the eval sets from the labelled Openings of #32: `uv run python -m evals.build_sets`. Run it once and commit."""

from pathlib import Path

import h3
import pyarrow.parquet as pq

from chicago_data_mcp.location import H3_RESOLUTION
from evals.items import DATASETS_DIR, EvalItem, eval_sets, write_items

OPENINGS_FILE = Path("data/out/openings.parquet")


def labelled_openings(path: Path) -> list[EvalItem]:
    columns = ["business_id", "category", "opening_date", "lat", "lng", "label", "excluded_reason"]
    return [
        EvalItem(
            business_id=row["business_id"],
            category=row["category"],
            opening_date=row["opening_date"],
            h3_cell=h3.latlng_to_cell(row["lat"], row["lng"], H3_RESOLUTION),
            outcome=int(row["label"]),
        )
        for row in pq.read_table(path, columns=columns).to_pylist()
        if row["excluded_reason"] is None and row["label"] is not None
    ]


if __name__ == "__main__":
    if not OPENINGS_FILE.exists():
        raise SystemExit(f"{OPENINGS_FILE} is missing. The Data & labels pipeline (#32) makes it.")
    DATASETS_DIR.mkdir(exist_ok=True)
    for name, items in eval_sets(labelled_openings(OPENINGS_FILE)).items():
        write_items(DATASETS_DIR / f"{name}.csv", items)
        print(f"{name}: {len(items)} Openings, {sum(i.outcome for i in items) / len(items):.0%} survived")
