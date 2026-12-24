"""Fails when a staged file is over the token limit, and says how to split it. The pre-commit hook runs it."""

import subprocess
import sys
from fnmatch import fnmatch
from pathlib import PurePosixPath

MAX_TOKENS = 5_000
BYTES_PER_TOKEN = 4

# Generated or recorded files: nobody edits them by hand, so there is nothing to split.
EXEMPT = [
    "uv.lock",
    "ui/package-lock.json",
    "contracts/schema/*",
    "contracts/ts/*",
    "ui/src/contracts/*",
    "ui/public/data/*",
    "data/*.csv",
    "data/*.json",
    "tests/*/census_responses/*",
    "evals/datasets/*",
    "judge/labels.csv",
    "reports/*",
    # Edited by hand, but kept whole on purpose.
    "PLAN.md",
]

GENERAL = """\
How to split a file:
  1. List the separate jobs the file does. Each job that can be named without "and" is a candidate file.
  2. Move one whole job at a time, with its types, constants and helpers. Name the new file after the job.
  3. Keep the public names importable from where callers import them now, or update every caller.
  4. Run the tests after each move. A split changes where code lives, not what it does.
Split at a boundary between jobs, even if the files come out uneven. Names such as `utils` or `part2` mean
the boundary is wrong. If no clean boundary exists, stop and ask the user."""

BY_KIND = {
    "python": """\
Python: a package is a deep module (README.md, "Package structure").
  - Keep the entry point small and move the detail into the package's `_internal/` folder.
  - Give a large idea its own folder, as `harness/agent/` does.
  - Check the result with `uv run lint-imports`: no cycles, no imports of another package's private files.""",
    "python test": """\
Python tests: split by the behaviour under test, one `test_<behaviour>.py` each.
  - Move shared fixtures to the nearest `conftest.py`, and shared fakes to `tests/fakes/`.""",
    "ui": """\
UI: split by responsibility.
  - Move each child component to its own `.tsx` file beside its parent.
  - Move logic that renders nothing into a plain `.ts` file in `ui/src/run/`, where it can be tested alone.
  - Move types that several files share into a file of their own.""",
    "ui test": """\
UI tests: split by the behaviour under test, and move shared sample data to a fixtures file.""",
    "markdown": """\
Markdown: keep what every reader needs, and move each section that only some readers need to its own file in `docs/`.
  - Leave one line in its place that links to the new file and says when to read it.
  - Move text, do not copy it: each fact stays in one place.""",
}


def kind_of(path: str) -> str | None:
    file = PurePosixPath(path)
    if file.suffix == ".py":
        return "python test" if file.parts[0] == "tests" else "python"
    if file.suffix in {".ts", ".tsx", ".js", ".mjs", ".cjs"}:
        return "ui test" if ".test." in file.name or ".spec." in file.name else "ui"
    return "markdown" if file.suffix == ".md" else None


def _git(*args: str) -> bytes:
    return subprocess.run(["git", *args], capture_output=True, check=True).stdout


def _changed_text_files(*base: str) -> set[str]:
    rows = _git("diff", "--cached", "--numstat", "--no-renames", "--diff-filter=AM", "-z", *base).decode().split("\0")
    # numstat marks a binary file with "-" in place of its line counts.
    return {row.split("\t", 2)[2] for row in rows if row and not row.startswith("-")}


def _staged_text_files() -> list[str]:
    files = _changed_text_files()
    merging = subprocess.run(["git", "rev-parse", "-q", "--verify", "MERGE_HEAD"], capture_output=True)
    if merging.returncode == 0:
        # A file taken unchanged from the other branch is not this commit's work.
        files &= _changed_text_files("MERGE_HEAD")
    return sorted(files)


def too_long() -> dict[str, int]:
    """Each staged text file over the limit -> its tokens. Reads the staged version, not the one on disk."""
    found = {}
    for path in _staged_text_files():
        if any(fnmatch(path, pattern) for pattern in EXEMPT):
            continue
        size = int(_git("cat-file", "-s", f":{path}"))
        if size > MAX_TOKENS * BYTES_PER_TOKEN:
            found[path] = size // BYTES_PER_TOKEN
    return found


def main() -> int:
    found = too_long()
    if not found:
        return 0
    lines = [f"File size: over the limit of {MAX_TOKENS:,} tokens (bytes / {BYTES_PER_TOKEN}):"]
    lines += [f"  {path}: about {tokens:,} tokens" for path, tokens in found.items()]
    kinds = dict.fromkeys(kind for path in found if (kind := kind_of(path)))
    print("\n\n".join(["\n".join(lines), GENERAL, *(BY_KIND[kind] for kind in kinds)]), file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
