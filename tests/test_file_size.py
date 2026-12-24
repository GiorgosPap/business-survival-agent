import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "scripts" / "check_file_size.py"
LIMIT_BYTES = 20_000


@pytest.fixture
def repo(tmp_path, monkeypatch):
    # Git sets these while a hook runs, and they would point the test at the real repo.
    for name in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
        monkeypatch.delenv(name, raising=False)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    return tmp_path


def _stage(repo: Path, path: str, content: bytes) -> None:
    file = repo / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(content)
    subprocess.run(["git", "add", path], cwd=repo, check=True)


def _check(repo: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, SCRIPT], cwd=repo, capture_output=True, text=True)


def test_a_file_at_the_limit_passes(repo):
    _stage(repo, "a.py", b"x" * LIMIT_BYTES)
    assert _check(repo).returncode == 0


@pytest.mark.parametrize(
    ("path", "guidance"),
    [
        ("harness/a b.py", "lint-imports"),
        ("tests/test_a.py", "conftest.py"),
        ("ui/src/A.tsx", "child component"),
        ("ui/src/A.test.tsx", "UI tests:"),
        ("GLOSSARY.md", "`docs/`"),
    ],
)
def test_a_file_over_the_limit_fails_with_guidance_for_its_kind(repo, path, guidance):
    _stage(repo, path, b"x" * (LIMIT_BYTES + 4))
    result = _check(repo)
    assert result.returncode == 1
    assert f"{path}: about 5,001 tokens" in result.stderr
    assert "How to split a file" in result.stderr
    assert guidance in result.stderr


@pytest.mark.parametrize(
    ("path", "content"),
    [("uv.lock", b"x"), ("ui/public/data/runs/a.json", b"x"), ("picture.gif", b"\0"), ("PLAN.md", b"x")],
)
def test_exempt_and_binary_files_pass(repo, path, content):
    _stage(repo, path, content * (LIMIT_BYTES * 2))
    assert _check(repo).returncode == 0


def test_the_staged_version_counts_not_the_one_on_disk(repo):
    _stage(repo, "a.py", b"x" * (LIMIT_BYTES * 2))
    (repo / "a.py").write_text("x")
    assert _check(repo).returncode == 1


def test_a_merge_checks_only_the_files_that_it_changes(repo):
    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=repo, check=True)

    _stage(repo, "a.py", b"x")
    git("commit", "-qm", "base")
    git("switch", "-qc", "other")
    _stage(repo, "theirs.py", b"x" * (LIMIT_BYTES * 2))
    git("commit", "-qm", "theirs")
    git("switch", "-q", "-")
    _stage(repo, "ours.py", b"x")
    git("commit", "-qm", "ours")
    git("merge", "-q", "--no-commit", "other")
    assert _check(repo).returncode == 0

    _stage(repo, "theirs.py", b"y" * (LIMIT_BYTES * 2))
    assert "theirs.py" in _check(repo).stderr
