"""Expected values are worked by hand or taken from published examples, never from the code under test."""

import pytest

from evals import accuracy_vs_majority, brier, cohen_kappa, paired_bootstrap, roc_auc


def test_auc_of_a_perfect_a_reversed_and_an_uninformative_ranking():
    assert roc_auc([0, 0, 1, 1], [0.1, 0.2, 0.8, 0.9]) == 1.0
    assert roc_auc([0, 0, 1, 1], [0.9, 0.8, 0.2, 0.1]) == 0.0
    assert roc_auc([0, 1, 0, 1], [0.5, 0.5, 0.5, 0.5]) == 0.5


def test_auc_of_the_scikit_learn_documentation_example():
    assert roc_auc([0, 0, 1, 1], [0.1, 0.4, 0.35, 0.8]) == 0.75


def test_auc_is_undefined_with_one_outcome():
    assert roc_auc([1, 1], [0.2, 0.9]) is None


def test_brier_is_the_mean_squared_error():
    assert brier([1, 0], [0.8, 0.4]) == pytest.approx(0.1)


def test_kappa_of_the_textbook_50_item_example():
    # 20 both yes, 15 both no, 5 + 10 disagreements: agreement 0.70, chance 0.50, kappa 0.40.
    first = [True] * 25 + [False] * 25
    second = [True] * 20 + [False] * 5 + [True] * 10 + [False] * 15

    assert cohen_kappa(first, second) == pytest.approx((0.7, 0.4))


def test_kappa_is_undefined_when_both_raters_always_say_the_same():
    assert cohen_kappa([True] * 5, [True] * 5) == (1.0, None)


def test_paired_bootstrap_of_a_forecast_against_itself_is_exactly_zero():
    y, p = [0, 1] * 20, [i / 40 for i in range(40)]

    assert paired_bootstrap(roc_auc, y, p, p) == (0.0, 0.0, 0.0)


def test_paired_bootstrap_separates_a_perfect_forecast_from_a_reversed_one():
    y = [0, 1] * 50

    diff, low, high = paired_bootstrap(roc_auc, y, [float(v) for v in y], [1.0 - v for v in y])

    assert (diff, low, high) == (1.0, 1.0, 1.0)


def test_paired_bootstrap_interval_holds_the_difference_and_repeats_with_its_seed():
    y = [0, 1, 1, 0, 1, 0, 1, 1, 0, 0] * 10
    a = [((i * 37) % 100) / 100 for i in range(100)]
    b = [0.5 + (0.1 if v else -0.1) * (i % 3 - 0.5) for i, v in enumerate(y)]

    diff, low, high = paired_bootstrap(brier, y, a, b)

    assert low < diff < high
    assert paired_bootstrap(brier, y, a, b) == (diff, low, high)


def test_accuracy_interval_is_the_published_wilson_one():
    # 15 of 20: Wilson 95% interval 0.531-0.888. The majority outcome is 12 of 20.
    outcomes = [1] * 12 + [0] * 8
    guesses = [1] * 9 + [0] * 3 + [0] * 6 + [1] * 2

    result = accuracy_vs_majority(outcomes, guesses)

    assert (result.accuracy, result.majority_rate) == (0.75, 0.6)
    assert (result.low, result.high) == pytest.approx((0.531, 0.888), abs=0.001)
    assert not result.beats_majority


def test_accuracy_beats_the_majority_only_when_the_whole_interval_does():
    assert accuracy_vs_majority([1, 0] * 50, [1, 0] * 50).beats_majority
