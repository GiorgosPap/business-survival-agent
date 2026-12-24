"""Turns the results of the stages into `reports/agent.{md,json}`."""

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from statistics import median
from typing import Any

from pydantic import BaseModel

from evals.agreement import QUESTIONS, Agreement
from evals.items import EvalItem
from evals.probe import Recall
from evals.runs import RunRecord
from evals.stats import accuracy_vs_majority, bootstrap, brier, paired_bootstrap, roc_auc
from judge import Judgement

REPORTS_DIR = Path("reports")
FAILURE_GATE = 0.05
METRICS = {"AUC": roc_auc, "Brier": brier}


class Row(BaseModel):
    section: str
    metric: str
    value: float | None
    low: float | None = None
    high: float | None = None
    n: int
    counts: Mapping[str, int] = {}
    note: str = ""
    prompt_hashes: Mapping[str, str]


def _share(part: int, whole: int) -> float | None:
    return part / whole if whole else None


def _gate(share: float | None, action: str) -> str:
    return f"above 5%: {action}" if share is not None and share > FAILURE_GATE else ""


def run_rows(records: Sequence[RunRecord], hashes: Mapping[str, str]) -> list[Row]:
    n = len(records)
    failures = Counter(r.ending for r in records if not r.answered)
    invalid = failures.pop("invalid_answer", 0)
    calls, failed_calls = sum(r.tool_calls for r in records), sum(r.failed_tool_calls for r in records)
    call_share, invalid_share = _share(failed_calls, calls), _share(invalid, n)
    unscored = Counter(r.ending for r in records if r.answered and r.p is None)
    checked = [r.numbers_ok for r in records if r.numbers_ok is not None]

    def row(section: str, metric: str, value: float | None, of: int, note: str = "", counts: Mapping[str, int] = {}) -> Row:
        return Row(section=section, metric=metric, value=value, n=of, note=note, counts=counts, prompt_hashes=hashes)

    rows = [
        row("Failures", "Failed tool calls", call_share, calls, _gate(call_share, "try qwen3:14b for gather_facts")),
        row("Failures", "Invalid answers", invalid_share, n, _gate(invalid_share, "add one repair round")),
        row("Failures", "Couldn't finish", _share(sum(failures.values()), n), n, counts=failures),
        row("Failures", "Answered, but not with this prediction", _share(sum(unscored.values()), n), n, counts=unscored),
    ]
    scored = [r for r in records if r.p is not None]
    y, p = [r.item.outcome for r in scored], [r.p for r in scored]
    left_out = {"Runs without a probability": n - len(scored)}
    for name, metric in METRICS.items():
        value, low, high = bootstrap(metric, y, p) or (None, None, None)
        rows.append(
            Row(section="Agent", metric=name, value=value, low=low, high=high, n=len(y), counts=left_out, prompt_hashes=hashes)
        )
    rows += [
        row("Agent", "Number check passed", _share(sum(checked), len(checked)), len(checked), "refusals are left out"),
        row("Agent", "Tokens per Run (median)", median(r.tokens for r in records), n),
        row("Agent", "Seconds per Run (median)", median(r.wall_ms for r in records) / 1000, n),
    ]
    return rows


def judge_rows(
    judgements: Mapping[str, Judgement | None], agreements: Mapping[str, Agreement], hashes: Mapping[str, str]
) -> list[Row]:
    verdicts = [j for j in judgements.values() if j]
    unparsed = {"replies that did not parse": len(judgements) - len(verdicts)}
    rows = []

    def add(metric: str, value: float | None, of: int, counts: Mapping[str, int], note: str = "") -> None:
        rows.append(Row(section="Judge", metric=metric, value=value, n=of, counts=counts, note=note, prompt_hashes=hashes))

    for question in QUESTIONS:
        passed = sum(getattr(j, question).verdict == "pass" for j in verdicts)
        add(f"{question}: passed", _share(passed, len(verdicts)), len(verdicts), unparsed)
        if found := agreements.get(question):
            fails = {"labelled fails": found.fails}
            add(f"{question}: agreement with the labels", found.agreement, found.n, fails)
            add(f"{question}: Cohen's κ", found.kappa, found.n, fails, "" if found.reliable else "unreliable: too few fails")
    return rows


def l1_rows(records: Sequence[RunRecord], forecasts: Mapping[str, float | None], hashes: Mapping[str, str]) -> list[Row]:
    """L1 against B2+N, on the Openings that have both."""
    failed = sum(p is None for p in forecasts.values())
    both = [r for r in records if r.model_p is not None and forecasts.get(r.item.business_id) is not None]
    y = [r.item.outcome for r in both]
    l1, b2n = [forecasts[r.item.business_id] for r in both], [r.model_p for r in both]
    left_out = {"Openings without both forecasts": len(records) - len(both)}
    rows = [
        Row(section="L1", metric="Replies that did not parse", value=_share(failed, len(forecasts)), n=len(forecasts), prompt_hashes=hashes)
    ]
    for name, metric in METRICS.items():
        for who, found in (
            ("L1", bootstrap(metric, y, l1)),
            ("B2+N", bootstrap(metric, y, b2n)),
            ("L1 − B2+N", paired_bootstrap(metric, y, l1, b2n)),
        ):
            value, low, high = found or (None, None, None)
            rows.append(
                Row(section="L1", metric=f"{name}, {who}", value=value, low=low, high=high, n=len(y), counts=left_out, prompt_hashes=hashes)
            )
    return rows


def probe_rows(items: Sequence[EvalItem], recalls: Mapping[str, Recall | None], hashes: Mapping[str, str]) -> list[Row]:
    answered = [(i.outcome, r.outcome) for i in items if (r := recalls[i.business_id]) and r.outcome is not None]
    unparsed = sum(r is None for r in recalls.values())
    rows = [
        Row(section="Memorisation", metric="Answered", value=_share(len(answered), len(items)), n=len(items),
            counts={"replies that did not parse": unparsed}, prompt_hashes=hashes)
    ]  # fmt: skip
    if not answered:
        return rows
    found = accuracy_vs_majority([outcome for outcome, _ in answered], [guess for _, guess in answered])
    note = "above the majority guess: disclose it on the About page" if found.beats_majority else "not above the majority guess"
    return [
        *rows,
        Row(section="Memorisation", metric="Accuracy when answered", value=found.accuracy, low=found.low, high=found.high,
            n=len(answered), note=note, prompt_hashes=hashes),
        Row(section="Memorisation", metric="Always guessing the majority outcome", value=found.majority_rate,
            n=len(answered), prompt_hashes=hashes),
    ]  # fmt: skip


def _number(value: float | None) -> str:
    if value is None:
        return "–"
    return f"{value:,.0f}" if abs(value) >= 100 else f"{value:.3f}"


def _markdown(title: str, summary: Mapping[str, Any], rows: Sequence[Row], pending: Sequence[str]) -> str:
    lines = [f"# {title}", "", *(f"- **{key}:** {value}" for key, value in summary.items())]
    lines += [f"- **Not done yet:** {what}" for what in pending]
    for section in dict.fromkeys(row.section for row in rows):
        lines += ["", f"## {section}", "", "| Metric | Value | 95% CI | n | Note | Prompts |", "|---|---|---|---|---|---|"]
        for row in (r for r in rows if r.section == section):
            interval = "" if row.low is None else f"{_number(row.low)} to {_number(row.high)}"
            hashes = ", ".join(f"{name} `{value}`" for name, value in row.prompt_hashes.items())
            note = "; ".join([*([row.note] if row.note else []), *(f"{what}: {n}" for what, n in row.counts.items())])
            lines.append(f"| {row.metric} | {_number(row.value)} | {interval} | {row.n} | {note} | {hashes} |")
    return "\n".join(lines) + "\n"


def write_report(name: str, title: str, summary: Mapping[str, Any], rows: Sequence[Row], pending: Sequence[str]) -> None:
    REPORTS_DIR.mkdir(exist_ok=True)
    body = {**summary, "pending": list(pending), "rows": [row.model_dump(mode="json") for row in rows]}
    (REPORTS_DIR / f"{name}.json").write_text(json.dumps(body, indent=2, ensure_ascii=False) + "\n")
    (REPORTS_DIR / f"{name}.md").write_text(_markdown(title, summary, rows, pending))
