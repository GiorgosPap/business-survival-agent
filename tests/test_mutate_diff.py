import subprocess

import pytest

from scripts.mutate_diff import changed_lines, functions

SOURCE = """\
LIMIT = 1


class Guard:
    def check(self):
        return LIMIT


async def run():
    return 2
"""


@pytest.fixture
def repo(tmp_path, monkeypatch):
    # Git sets these while a hook runs, and they would point the test at the real repo.
    for name in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "harness").mkdir()
    (tmp_path / "harness" / "guards.py").write_text(SOURCE)
    (tmp_path / "other.py").write_text(SOURCE)
    _git("init", "-q", "-b", "main")
    _git("add", ".")
    _git("commit", "-qm", "base")
    _git("switch", "-qc", "work")
    return tmp_path


def _git(*args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True)


def test_functions_have_the_names_that_mutmut_gives_them(repo):
    names = [name for name, _ in functions("harness/guards.py")]
    assert names == ["harness.guards.xǁGuardǁcheck__mutmut_", "harness.guards.x_run__mutmut_"]


def test_committed_uncommitted_and_new_files_in_the_package_count(repo):
    guards = repo / "harness" / "guards.py"
    guards.write_text(SOURCE.replace("return LIMIT", "return LIMIT + 1"))
    _git("commit", "-qam", "committed")
    guards.write_text(guards.read_text().replace("return 2", "return 3"))
    (repo / "harness" / "new.py").write_text("A = 1\nB = 2\n")
    (repo / "other.py").write_text("")

    assert changed_lines() == {"harness/guards.py": {6, 10}, "harness/new.py": {1, 2}}


def test_deleted_lines_and_files_select_nothing(repo):
    (repo / "harness" / "guards.py").unlink()
    assert changed_lines() == {}


def test_without_a_main_branch_it_stops_instead_of_passing(repo):
    _git("branch", "-qD", "main")
    with pytest.raises(SystemExit, match="Found neither"):
        changed_lines()


def test_since_leaves_out_the_earlier_commits_of_the_branch(repo):
    guards = repo / "harness" / "guards.py"
    guards.write_text(SOURCE.replace("return LIMIT", "return LIMIT + 1"))
    _git("commit", "-qam", "the implementer")
    _git("tag", "start")
    guards.write_text(guards.read_text().replace("return 2", "return 3"))
    _git("commit", "-qam", "the reviewer")

    assert changed_lines("start") == {"harness/guards.py": {10}}
