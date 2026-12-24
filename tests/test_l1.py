import json
from datetime import date

import pytest

from evals import EvalItem
from evals.l1 import FEATURES, forecast
from fakes import ScriptedChatModel, reply

ITEM = EvalItem(
    business_id="394447-1", category="cafes", opening_date=date(2023, 4, 4), h3_cell="8f2664ca6c8915b", outcome=1
)
VALUES = {**dict.fromkeys(FEATURES, 3), "past_survival_150": None, "busy_cta": 1.85}


async def test_the_forecast_is_the_probability_in_the_reply():
    assert (await forecast(ScriptedChatModel.of(reply('{"p": 0.37}')), ITEM, 0.58, VALUES)).p == 0.37


async def test_the_model_sees_the_features_but_neither_the_business_nor_its_place():
    model = ScriptedChatModel.of(reply('{"p": 0.37}'))

    await forecast(model, ITEM, 0.58, VALUES)

    for part in ("cafes", "2023-04", "0.58", "busy_cta: 1.85", "past_survival_150: unknown", *FEATURES):
        assert part in model.seen_text
    assert ITEM.business_id not in model.seen_text
    assert ITEM.h3_cell not in model.seen_text


@pytest.mark.parametrize(
    "text", ["about 40%", "{", json.dumps({"p": 1.4}), json.dumps({"p": None}), json.dumps({"probability": 0.4})]
)
async def test_a_reply_that_does_not_parse_is_a_failure_not_a_crash(text):
    assert await forecast(ScriptedChatModel.of(reply(text)), ITEM, 0.58, VALUES) is None
