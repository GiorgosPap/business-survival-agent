import ast
import builtins
import inspect

from harness.comparators import claim_figures


def check(text: str, *facts: object) -> bool:
    ok, _ = claim_figures.match("question", [{"text": text, "facts": list(facts)}])
    return ok


def test_a_percent_matches_a_probability_it_rounds_from():
    assert check("The model gives about 61%.", 0.612)


def test_a_percent_that_the_probability_does_not_round_to_fails():
    assert not check("The model gives 62%.", 0.612)


def test_a_figure_matches_at_the_precision_it_is_written():
    assert check("The model gives 61.2%.", 0.6124)
    assert not check("The model gives 61.3%.", 0.6124)
    assert not check("The model gives 61%.", 0.6151)


def test_a_gap_between_two_cited_values_counts_as_cited():
    assert check("That is 9 points above the Category Average.", 0.612, 0.52)
    assert not check("That is 12 points above the Category Average.", 0.612, 0.52)


def test_a_range_takes_its_unit_from_its_second_number():
    assert check("The interval is 52–68%.", [0.52, 0.68])


def test_digits_inside_an_id_are_not_figures():
    assert check("See tr_01 for the H3 cell.", 0.612)


def test_a_figure_with_no_cited_value_fails_and_says_which():
    ok, detail = claim_figures.match("question", [{"text": "Fine.", "facts": []}, {"text": "About 40%.", "facts": []}])
    assert not ok
    assert "claim 1" in detail and "'40'" in detail


ENGINE_BUILTINS = ("True", "False", "None", "str", "int", "float", "bool", "len", "min", "max", "sum", "sorted",
                   "any", "all", "set", "list", "dict", "tuple", "isinstance", "range", "enumerate", "zip", "abs", "round")


def test_the_comparator_runs_from_its_own_source_alone_as_the_engine_runs_it():
    source = inspect.getsource(claim_figures.match)
    assert not [n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Import | ast.ImportFrom)]
    namespace = {"__builtins__": {name: getattr(builtins, name) for name in ENGINE_BUILTINS}}
    exec(compile(source, "<comparator>", "exec"), namespace)

    assert namespace["match"]("q", [{"text": "About 61%, 9 points above.", "facts": [0.612, 0.52]}])[0]
    assert not namespace["match"]("q", [{"text": "About 62%.", "facts": [0.612]}])[0]
