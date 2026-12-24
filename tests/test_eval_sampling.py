from collections import Counter
from datetime import date

import pytest

from evals import EvalItem, eval_sets, read_items, write_items

CELL = "8f2664c1a4d1a1a"


def opening(n: int, category: str, year: int) -> EvalItem:
    return EvalItem(
        business_id=f"{year}{n:05d}-1", category=category, opening_date=date(year, 1 + n % 12, 1), h3_cell=CELL, outcome=n % 2
    )


@pytest.fixture
def openings() -> list[EvalItem]:
    shares = {"restaurants": 600, "cafes": 300, "fitness": 100}
    return [opening(i + 1000 * k, c, y) for y in (2021, 2022, 2023) for k, (c, n) in enumerate(shares.items()) for i in range(n)]


def ids(items: list[EvalItem]) -> set[str]:
    return {item.business_id for item in items}


def test_each_set_has_its_size_and_its_year(openings):
    sets = eval_sets(openings)

    assert {name: len(items) for name, items in sets.items()} == {"dev-50": 50, "val-500": 500, "test-2023": 1000}
    assert {name: {i.opening_date.year for i in items} for name, items in sets.items()} == {
        "dev-50": {2022}, "val-500": {2023}, "test-2023": {2023},
    }  # fmt: skip


def test_categories_keep_their_share_of_the_openings(openings):
    sets = eval_sets(openings)

    assert Counter(i.category for i in sets["dev-50"]) == {"restaurants": 30, "cafes": 15, "fitness": 5}
    assert Counter(i.category for i in sets["val-500"]) == {"restaurants": 300, "cafes": 150, "fitness": 50}


def test_shares_that_do_not_divide_evenly_still_give_the_exact_size():
    openings = [opening(i + 1000 * k, c, y) for y in (2022, 2023) for k, c in enumerate("abc") for i in range(334)]

    sets = eval_sets(openings)

    assert sorted(Counter(i.category for i in sets["dev-50"]).values()) == [16, 17, 17]
    assert len(sets["val-500"]) == 500


def test_val_is_part_of_test_and_shares_nothing_with_dev(openings):
    sets = eval_sets(openings)

    assert ids(sets["val-500"]) < ids(sets["test-2023"])
    assert not ids(sets["dev-50"]) & ids(sets["val-500"])


def test_the_same_openings_in_any_order_give_the_same_sets(openings):
    assert eval_sets(openings) == eval_sets(openings[::-1])


def test_too_few_openings_is_an_error_not_a_smaller_set(openings):
    with pytest.raises(ValueError, match="val-500"):
        eval_sets([o for o in openings if o.opening_date.year == 2022])


def test_a_set_reads_back_as_it_was_written(openings, tmp_path):
    written = eval_sets(openings)["dev-50"]

    write_items(tmp_path / "dev-50.csv", written)

    assert (tmp_path / "dev-50.csv").read_text().splitlines()[0] == "business_id,category,opening_date,h3_cell,outcome"
    assert read_items(tmp_path / "dev-50.csv") == written


def test_the_question_names_the_category_the_cell_and_the_month():
    item = EvalItem(business_id="1-1", category="personal_care", opening_date=date(2023, 4, 9), h3_cell=CELL, outcome=1)

    assert item.question == f"Will a personal care business at {CELL} opening 2023-04 survive?"
