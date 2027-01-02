"""Runs mutmut on the `harness/` functions that your branch changed, committed or not, and lists the survivors.

    uv run python scripts/mutate_diff.py
    uv run python scripts/mutate_diff.py --since abc1234                # only what changed after this commit
    uv run python scripts/mutate_diff.py harness/_internal/guards.py    # every function in these files

mutmut names mutants by function, so a change to one line selects its whole function.
"""

import argparse
import ast
import re
import subprocess
import sys
from collections.abc import Iterator
from fnmatch import fnmatch
from pathlib import Path

PACKAGE = "harness"
SURVIVED = ("survived", "no tests")
# mutmut stops with this message when no mutant has one of the names.
NO_MATCH = "Filtered for specific mutants, but nothing matches"
HUNK = re.compile(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@")


def git(*args: str) -> list[str]:
    command = ["git", "-c", "core.quotePath=off", *args]
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout.splitlines()


def diff_base() -> str:
    for ref in ("origin/main", "main"):
        found = subprocess.run(["git", "merge-base", "HEAD", ref], capture_output=True, text=True)
        if found.returncode == 0:
            return found.stdout.strip()
    # Without a base, "nothing changed" would be a false pass.
    sys.exit("Found neither origin/main nor main to compare with. Fetch main, or name the files to mutate.")


def changed_lines(since: str | None = None) -> dict[str, set[int]]:
    """Each Python file in the package that changed since the commit, or on the branch -> its added or changed lines."""
    base = since or diff_base()
    print(f"Changes since {base[:7]}:")
    lines: dict[str, set[int]] = {}
    file = ""
    for line in git("diff", "-U0", "--no-color", "--no-ext-diff", base, "--", f"{PACKAGE}/*.py"):
        if line.startswith("+++ "):
            file = line.removeprefix("+++ b/")
        elif hunk := HUNK.match(line):
            start, count = int(hunk[1]), int(hunk[2] or 1)
            lines.setdefault(file, set()).update(range(start, start + count))
    for path in git("ls-files", "--others", "--exclude-standard", "--", f"{PACKAGE}/*.py"):
        lines[path] = all_lines(path)
    return {path: numbers for path, numbers in lines.items() if numbers}


def all_lines(path: str) -> set[int]:
    return set(range(1, len(Path(path).read_text().splitlines()) + 1))


def functions(path: str) -> Iterator[tuple[str, range]]:
    """The name mutmut gives each function in the file, without the mutant's number, and the function's lines."""
    module = ".".join(Path(path).with_suffix("").parts).removesuffix(".__init__")
    for node in ast.parse(Path(path).read_text()).body:
        members = node.body if isinstance(node, ast.ClassDef) else [node]
        for member in members:
            if isinstance(member, ast.FunctionDef | ast.AsyncFunctionDef):
                name = f"xǁ{node.name}ǁ{member.name}" if isinstance(node, ast.ClassDef) else f"x_{member.name}"
                yield f"{module}.{name}__mutmut_", range(member.lineno, member.end_lineno + 1)


def mutants(patterns: list[str]) -> dict[str, str]:
    """Each mutant that matches -> its status."""
    output = subprocess.run(["mutmut", "results", "--all", "true"], capture_output=True, text=True, check=True).stdout
    rows = (row.strip().rsplit(": ", 1) for row in output.splitlines() if ": " in row)
    return {name: status for name, status in rows if any(fnmatch(name, pattern) for pattern in patterns)}


def main(paths: list[str], since: str | None) -> int:
    lines = {path: all_lines(path) for path in paths} if paths else changed_lines(since)
    patterns = [f"{name}*" for path in lines for name, span in functions(path) if lines[path].intersection(span)]
    if not patterns:
        print(f"Nothing to mutate: no changed or named function in {PACKAGE}/.")
        return 1 if paths else 0
    print(*(f"  {pattern.removesuffix('__mutmut_*')}" for pattern in patterns), sep="\n", flush=True)

    run = subprocess.run(["mutmut", "run", *patterns], stderr=subprocess.PIPE, text=True)
    if NO_MATCH in run.stderr:
        print("These functions have nothing that mutmut can change.")
        return 0
    if run.returncode:
        print(run.stderr, file=sys.stderr)
        return run.returncode
    found = mutants(patterns)
    survivors = [name for name, status in found.items() if status in SURVIVED]
    print(f"\n{len(survivors)} of {len(found)} mutants survived.")
    for name in survivors:
        print(subprocess.run(["mutmut", "show", name], capture_output=True, text=True).stdout)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="*")
    parser.add_argument("--since", metavar="COMMIT")
    args = parser.parse_args()
    if args.paths and args.since:
        parser.error("give files or --since, not both")
    sys.exit(main(args.paths, args.since))
