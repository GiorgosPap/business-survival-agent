import pytest
from pydantic import BaseModel

from evals import store as store_module
from evals.store import Store, Unavailable


class Result(BaseModel):
    text: str


@pytest.fixture
def store(tmp_path, monkeypatch) -> Store[Result]:
    monkeypatch.setattr(store_module, "CACHE_DIR", tmp_path)
    return Store("dev-50", "runs", Result, {"model": "a"}, looks_down=lambda r: r.text == "down")


def answering(*replies: str, asked: list | None = None):
    left = iter(replies)

    async def work(key: str) -> Result:
        if asked is not None:
            asked.append(key)
        return Result(text=next(left))

    return work


async def test_finished_work_is_not_done_again(store):
    await store.fill("ab", answering("1", "2"))
    asked = []

    results = await store.fill("abc", answering("3", asked=asked))

    assert asked == ["c"]
    assert [r.text for r in results.values()] == ["1", "2", "3"]


async def test_an_outage_stops_the_work_and_its_failures_are_tried_again(store):
    with pytest.raises(Unavailable):
        await store.fill("abcdef", answering("1", "down", "down", "down"))
    asked = []

    await store.fill("abcdef", answering("2", "3", "4", "5", "6", asked=asked))

    assert asked == list("bcdef")


async def test_a_single_failure_between_good_results_is_a_result(store):
    await store.fill("abc", answering("1", "down", "3"))

    assert [r.text for r in store.read().values()] == ["1", "down", "3"]


async def test_a_line_cut_off_by_a_crash_is_done_again(store, tmp_path):
    await store.fill("ab", answering("1", "2"))
    [path] = tmp_path.rglob("*.jsonl")
    path.write_text(path.read_text()[:-8])
    asked = []

    await store.fill("abc", answering("2", "3", asked=asked))

    assert asked == ["b", "c"]
    assert list(store.read()) == ["a", "b", "c"]
