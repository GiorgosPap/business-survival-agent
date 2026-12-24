"""Label 150 `val-500` answers blind, before the judge runs: `uv run python -m judge.label`.

It never reads a verdict of the judge. Each label is saved at once, so you can stop and go on later.
"""

from evals.agent import LABELLED_SET, run_store
from evals.items import DATASETS_DIR, read_items
from evals.runs import runs_to_label
from harness import Config
from judge.labels import LABELS_FILE, Label, add_label, read_labels


def _ask(question: str) -> bool:
    while (reply := input(f"{question} [y/n] ").strip().lower()) not in ("y", "n"):
        pass
    return reply == "y"


def main() -> None:
    dataset = DATASETS_DIR / f"{LABELLED_SET}.csv"
    records = run_store(LABELLED_SET, Config()).read()
    # The draw is only fixed once every Run is there.
    if not dataset.exists() or len(records) < len(read_items(dataset)):
        raise SystemExit(f"First finish the Runs: `python -m evals.agent --set {LABELLED_SET}`.")
    chosen = runs_to_label(list(records.values()))
    done = {label.run_id for label in read_labels()}
    todo = [record for record in chosen if record.run_id not in done]
    for n, record in enumerate(todo, start=len(chosen) - len(todo) + 1):
        print(f"\n{'─' * 80}\n{n} of {len(chosen)}\n\n{record.judged.as_text()}\n")
        grounded = _ask("Grounded: does every sentence say what its cited tool result says?")
        consistent = _ask("Consistent: does the wording fit the probability and its interval?")
        add_label(Label(run_id=record.run_id, grounded=grounded, consistent=consistent))
    print(f"All {len(chosen)} labels are in {LABELS_FILE}. Now run `python -m evals.agent --set {LABELLED_SET}` again.")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nStopped. Your labels are saved.")
