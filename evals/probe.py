"""The memorisation probe: does the LLM already know which Businesses closed (#31)?

The only place where the name of a Business reaches an LLM.
"""

import hashlib
import random
from collections.abc import Sequence
from typing import Literal

import psycopg
from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel

from evals.items import SEED, EvalItem
from harness import ask_json

PROBE_SIZE = 100

PROMPT = """\
This business opened in Chicago in {year}: {name}, {address}.
Was it still in business two years later? Answer "open", "closed" or, when you do not know, "dont_know"."""

PROBE_PROMPT_HASHES = {"probe": hashlib.sha256(PROMPT.encode()).hexdigest()[:8]}


class Recall(BaseModel):
    answer: Literal["open", "closed", "dont_know"]

    @property
    def outcome(self) -> int | None:
        return {"open": 1, "closed": 0, "dont_know": None}[self.answer]


def probe_items(items: Sequence[EvalItem]) -> list[EvalItem]:
    return random.Random(SEED).sample(items, min(PROBE_SIZE, len(items)))


def names(database_url: str, items: Sequence[EvalItem]) -> dict[str, tuple[str, str]]:
    """The trading name and address of each Business."""
    query = "SELECT business_id, trading_name, address FROM businesses WHERE business_id = ANY(%s)"
    with psycopg.connect(database_url) as conn:
        found = {row[0]: (row[1], row[2]) for row in conn.execute(query, ([i.business_id for i in items],))}
    if missing := [i.business_id for i in items if i.business_id not in found]:
        raise LookupError(f"{len(missing)} Openings of the eval set are not in the database, such as {missing[0]}")
    return found


async def recall(model: BaseChatModel, item: EvalItem, name: str, address: str) -> Recall | None:
    return await ask_json(model, Recall, PROMPT.format(year=item.opening_date.year, name=name, address=address))
