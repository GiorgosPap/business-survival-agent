from evals.agreement import agreement
from judge import Judgement, Label


def judged(grounded: bool, consistent: bool = True) -> Judgement:
    verdicts = {"grounded": grounded, "consistent": consistent}
    return Judgement.model_validate({k: {"verdict": "pass" if v else "fail", "reason": ""} for k, v in verdicts.items()})


def label(run_id: int, grounded: bool, consistent: bool = True) -> Label:
    return Label(run_id=str(run_id), grounded=grounded, consistent=consistent)


def test_each_question_has_its_own_agreement_kappa_and_count_of_fails():
    # The textbook 50-item table: 20 both pass, 15 both fail, 5 + 10 disagreements.
    mine = [True] * 25 + [False] * 25
    judges = [True] * 20 + [False] * 5 + [True] * 10 + [False] * 15
    labels = [label(i, g) for i, g in enumerate(mine)]

    result = agreement(labels, {str(i): judged(g) for i, g in enumerate(judges)})

    grounded, consistent = result["grounded"], result["consistent"]
    assert (grounded.n, round(grounded.agreement, 6), round(grounded.kappa, 6), grounded.fails) == (50, 0.7, 0.4, 25)
    assert grounded.reliable
    assert (consistent.agreement, consistent.kappa, consistent.fails, consistent.reliable) == (1.0, None, 0, False)


def test_kappa_with_fewer_than_ten_labelled_fails_is_unreliable():
    def reliable(fails: int) -> bool:
        labels = [label(i, i >= fails) for i in range(150)]
        return agreement(labels, {str(i): judged(i >= fails) for i in range(150)})["grounded"].reliable

    assert (reliable(9), reliable(10)) == (False, True)


def test_only_runs_with_both_a_label_and_a_verdict_count():
    labels = [label(1, True), label(2, True), label(3, False)]

    result = agreement(labels, {"1": judged(True), "2": None, "9": judged(False)})

    assert result["grounded"].n == 1


def test_no_shared_run_gives_no_result():
    assert agreement([label(1, True)], {}) == {}
