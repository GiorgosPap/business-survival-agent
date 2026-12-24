"""How far the judge agrees with the owner's labels."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from evals.stats import cohen_kappa
from judge import Judgement, Label

MIN_FAILS = 10
QUESTIONS = ("grounded", "consistent")


@dataclass(frozen=True)
class Agreement:
    n: int
    agreement: float
    kappa: float | None
    # Answers the owner failed. With few of them, a judge that always says "pass" looks good.
    fails: int

    @property
    def reliable(self) -> bool:
        return self.fails >= MIN_FAILS


def agreement(labels: Sequence[Label], judgements: Mapping[str, Judgement | None]) -> dict[str, Agreement]:
    """By question, over the Runs that have both a label and a verdict. Empty when there are none."""
    pairs = [(label, verdict) for label in labels if (verdict := judgements.get(label.run_id))]
    if not pairs:
        return {}
    result = {}
    for question in QUESTIONS:
        mine = [getattr(label, question) for label, _ in pairs]
        judges = [getattr(verdict, question).verdict == "pass" for _, verdict in pairs]
        result[question] = Agreement(len(pairs), *cohen_kappa(mine, judges), fails=mine.count(False))
    return result
