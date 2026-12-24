"""Runs the agent on an eval set and reports how good it is (#31): `uv run python -m evals.agent [--set dev-50|val-500]`.

The stages are the agent Runs, the judge, the L1 ablation and the memorisation probe. Each keeps its finished work
in `evals/cache/`, so the same command goes on after a stop. On `val-500` the judge waits for the blind labels.
"""

import argparse
import asyncio
from datetime import UTC, datetime

from chicago_data_mcp.config import Settings
from evals import l1, probe
from evals.agreement import agreement
from evals.items import DATASETS_DIR, EvalItem, read_items
from evals.report import judge_rows, l1_rows, probe_rows, run_rows, write_report
from evals.runs import RunRecord, looks_down, recording_harness, run_item, runs_to_label
from evals.store import Store, Unavailable
from harness import Config, Prompts, RoleModel, init_role_model
from judge import JudgeConfig, Judgement, judge_answer, read_labels

LABELLED_SET = "val-500"


def _model_settings(model: RoleModel) -> dict:
    return {"model": model.model, "kwargs": dict(model.kwargs)}


def run_store(set_name: str, config: Config) -> Store[RunRecord]:
    limits = config.limits
    settings = {
        "prompts": dict(Prompts(config.prompt_versions).hashes),
        "models": {role: _model_settings(model) for role, model in config.models.items()},
        "limits": [limits.tool_calls, limits.time_s, limits.tokens, limits.cost_usd],
    }
    return Store(set_name, "runs", RunRecord, settings, looks_down)


async def _agent_runs(set_name: str, items: list[EvalItem], config: Config) -> list[RunRecord]:
    harness, traces = recording_harness(config)
    by_id = {item.business_id: item for item in items}
    done = await run_store(set_name, config).fill(by_id, lambda key: run_item(harness, traces, by_id[key]))
    return list(done.values())


async def _judgements(set_name: str, records: list[RunRecord], judge: JudgeConfig) -> dict[str, Judgement | None]:
    model = init_role_model(judge.model)
    answers = {r.run_id: r.judged for r in records if r.judged}
    store = Store(set_name, "judge", Judgement, [_model_settings(judge.model), judge.prompt_hashes])
    return await store.fill(answers, lambda run_id: judge_answer(model, judge, answers[run_id]))


async def _l1_forecasts(
    set_name: str, records: list[RunRecord], agent_model: RoleModel, features: dict[str, dict]
) -> dict[str, float | None]:
    settings = agent_model.with_ollama(reasoning=True, temperature=0)
    model = init_role_model(settings)
    averages = {r.item.category: r.category_average for r in records if r.category_average is not None}
    items = {r.item.business_id: r.item for r in records if r.item.category in averages}

    async def ask(key: str) -> l1.Forecast | None:
        return await l1.forecast(model, items[key], averages[items[key].category], features[key])

    store = Store(set_name, "l1", l1.Forecast, [_model_settings(settings), l1.L1_PROMPT_HASHES])
    return {key: found and found.p for key, found in (await store.fill(items, ask)).items()}


async def _recalls(
    set_name: str, items: list[EvalItem], agent_model: RoleModel, named: dict[str, tuple[str, str]]
) -> dict[str, probe.Recall | None]:
    settings = agent_model.with_ollama(reasoning=False, temperature=0)
    model = init_role_model(settings)
    by_id = {item.business_id: item for item in items}
    store = Store(set_name, "probe", probe.Recall, [_model_settings(settings), probe.PROBE_PROMPT_HASHES])
    return await store.fill(by_id, lambda key: probe.recall(model, by_id[key], *named[key]))


def _missing_inputs(set_name: str, config: Config) -> list[str]:
    """What would make an overnight eval worthless or stop it half-way, checked before the first Run."""
    missing = []
    if not (DATASETS_DIR / f"{set_name}.csv").exists():
        missing.append(f"evals/datasets/{set_name}.csv: make it with `python -m evals.build_sets` (needs #32)")
    if "models-mcp" not in config.servers:
        missing.append("models-mcp: set MODELS_MCP_URL; without score_openings every Run is a refusal (needs #56)")
    if not l1.FEATURES_FILE.exists():
        missing.append(f"{l1.FEATURES_FILE}: the L1 ablation reads it (needs #33)")
    return missing


async def evaluate(set_name: str) -> None:
    config = Config()
    judge = JudgeConfig()
    if missing := _missing_inputs(set_name, config):
        raise SystemExit("\n".join(["The eval cannot start. Missing:", *(f"- {m}" for m in missing)]))
    items = read_items(DATASETS_DIR / f"{set_name}.csv")
    agent_model = config.models["write_answer"]
    probed = probe.probe_items(items)
    # Read now, so that a missing row stops the eval here and not after a night of Runs.
    named = probe.names_and_addresses(Settings().database_url, probed)
    features = l1.load_features()
    if without := [i.business_id for i in items if i.business_id not in features]:
        raise SystemExit(f"{len(without)} Openings have no row in {l1.FEATURES_FILE}, such as {without[0]}")

    records = await _agent_runs(set_name, items, config)
    rows = run_rows(records, Prompts(config.prompt_versions).hashes)
    pending = []
    labels = read_labels()
    unlabelled = {r.run_id for r in runs_to_label(records)} - {label.run_id for label in labels}
    if set_name == LABELLED_SET and unlabelled:
        pending.append(f"the judge: {len(unlabelled)} Runs need a blind label first (`python -m judge.label`)")
    else:
        judgements = await _judgements(set_name, records, judge)
        rows += judge_rows(judgements, agreement(labels, judgements), judge.prompt_hashes)
    rows += l1_rows(records, await _l1_forecasts(set_name, records, agent_model, features), l1.L1_PROMPT_HASHES)
    rows += probe_rows(probed, await _recalls(set_name, probed, agent_model, named), probe.PROBE_PROMPT_HASHES)

    summary = {
        "set": set_name,
        "date": datetime.now(UTC).date().isoformat(),
        **{role: model.model for role, model in config.models.items()},
        "judge": judge.model.model,
        "judge_prompt_version": judge.prompt_version,
    }
    # A debugging report never replaces the real one.
    name = "agent" if set_name == LABELLED_SET else f"agent-{set_name}"
    write_report(name, f"Agent eval on {set_name}", summary, rows, pending)
    print(f"wrote reports/{name}.md and reports/{name}.json")
    for what in pending:
        print(f"not done yet: {what}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--set", choices=["dev-50", LABELLED_SET], default=LABELLED_SET)
    try:
        asyncio.run(evaluate(parser.parse_args().set))
    except Unavailable as e:
        raise SystemExit(f"Stopped: {e}\nCheck Ollama and the MCP servers, then run the same command again.") from e
