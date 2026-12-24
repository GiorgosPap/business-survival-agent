"""The metrics of the eval reports. `evals.models` (#33) uses the same bootstrap."""

import math
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass

Metric = Callable[[Sequence[int], Sequence[float]], float | None]

RESAMPLES = 1000
_Z95 = 1.959964


def roc_auc(y: Sequence[int], p: Sequence[float]) -> float | None:
    """None when only one outcome is present."""
    positives = sum(y)
    negatives = len(y) - positives
    if not positives or not negatives:
        return None
    order = sorted(range(len(p)), key=p.__getitem__)
    rank_sum, i = 0.0, 0
    while i < len(order):
        j = i
        while j < len(order) and p[order[j]] == p[order[i]]:
            j += 1
        tied_rank = (i + 1 + j) / 2
        rank_sum += tied_rank * sum(y[k] for k in order[i:j])
        i = j
    return (rank_sum - positives * (positives + 1) / 2) / (positives * negatives)


def brier(y: Sequence[int], p: Sequence[float]) -> float:
    return sum((a - b) ** 2 for a, b in zip(y, p, strict=True)) / len(y)


def _percentile(values: list[float], share: float) -> float:
    at = share * (len(values) - 1)
    low = math.floor(at)
    high = min(low + 1, len(values) - 1)
    return values[low] + (values[high] - values[low]) * (at - low)


def _interval(statistic: Callable[[list[int]], float | None], n: int, seed: int) -> tuple[float, float]:
    """The percentile 95% interval over resampled Openings. A resample with no defined value is left out."""
    rng = random.Random(seed)
    values = [v for _ in range(RESAMPLES) if (v := statistic(rng.choices(range(n), k=n))) is not None]
    values.sort()
    return _percentile(values, 0.025), _percentile(values, 0.975)


def bootstrap(metric: Metric, y: Sequence[int], p: Sequence[float], seed: int = 0) -> tuple[float, float, float] | None:
    """(value, low, high), or None when the metric has no value on the full sample."""
    value = metric(y, p) if y else None
    if value is None:
        return None
    return value, *_interval(lambda rows: metric([y[i] for i in rows], [p[i] for i in rows]), len(y), seed)


def paired_bootstrap(
    metric: Metric, y: Sequence[int], a: Sequence[float], b: Sequence[float], seed: int = 0
) -> tuple[float, float, float] | None:
    """`metric(a) - metric(b)` on the same Openings as (difference, low, high)."""

    def difference(rows: Sequence[int]) -> float | None:
        outcomes = [y[i] for i in rows]
        of_a, of_b = metric(outcomes, [a[i] for i in rows]), metric(outcomes, [b[i] for i in rows])
        return None if of_a is None or of_b is None else of_a - of_b

    value = difference(range(len(y))) if y else None
    return None if value is None else (value, *_interval(difference, len(y), seed))


def cohen_kappa(first: Sequence[bool], second: Sequence[bool]) -> tuple[float, float | None]:
    """(agreement, kappa). Kappa is None when chance alone already explains full agreement."""
    n = len(first)
    agreement = sum(a == b for a, b in zip(first, second, strict=True)) / n
    yes_first, yes_second = sum(first) / n, sum(second) / n
    chance = yes_first * yes_second + (1 - yes_first) * (1 - yes_second)
    return agreement, None if chance == 1 else (agreement - chance) / (1 - chance)


@dataclass(frozen=True)
class Accuracy:
    accuracy: float
    low: float
    high: float
    majority_rate: float

    @property
    def beats_majority(self) -> bool:
        return self.low > self.majority_rate


def accuracy_vs_majority(outcomes: Sequence[int], guesses: Sequence[int]) -> Accuracy:
    """Accuracy with its Wilson 95% interval, next to always guessing the majority outcome."""
    n = len(outcomes)
    share = sum(o == g for o, g in zip(outcomes, guesses, strict=True)) / n
    spread = _Z95**2 / n
    centre = (share + spread / 2) / (1 + spread)
    half = _Z95 * math.sqrt(share * (1 - share) / n + spread / (4 * n)) / (1 + spread)
    survived = sum(outcomes) / n
    return Accuracy(share, centre - half, centre + half, max(survived, 1 - survived))
