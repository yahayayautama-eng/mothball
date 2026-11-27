import os
import shutil
import subprocess
import sys

import pytest

from mothball.gitinfo import git_state, parse_status

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


def git(root, *args):
    subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                   check=True, capture_output=True)


def commit_one(root, msg="first commit"):
    git(root, "init", "-q")
    (root / "a.txt").write_text("hi")
    git(root, "add", "a.txt")
    git(root, "commit", "-q", "-m", msg)


def test_parse_status_counts_changes_and_ahead():
    text = ("# branch.oid abc\n# branch.head main\n# branch.upstream origin/main\n# branch.ab +2 -0\n"
            "1 .M N... 100644 100644 100644 a b f.py\n? new.txt\n")
    assert parse_status(text) == (2, 2)


def test_parse_status_without_upstream():
    assert parse_status("# branch.oid abc\n# branch.head main\n") == (0, None)


def test_not_a_repo(tmp_path):
    assert git_state(tmp_path).is_repo is False


def test_clean_repo_without_remote(tmp_path):
    commit_one(tmp_path)
    st = git_state(tmp_path)
    assert (st.is_repo, st.status_ok, st.dirty, st.has_remote, st.ahead) == (True, True, 0, False, None)
    assert st.subjects == ["first commit"] and st.last_commit > 0


def test_untracked_file_is_dirty(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / "b.txt").write_text("x")
    assert git_state(tmp_path).dirty == 1


def test_git_state_does_not_rewrite_index(tmp_path):
    commit_one(tmp_path)
    os.utime(tmp_path / "a.txt", None)   # a stat change makes a plain `git status` refresh the index
    idx = tmp_path / ".git" / "index"
    before = idx.stat().st_mtime_ns
    git_state(tmp_path)
    assert idx.stat().st_mtime_ns == before


@pytest.mark.skipif(sys.platform != "win32", reason="hook is a .bat file")
def test_repo_config_cannot_run_a_program(tmp_path):
    git(tmp_path, "init", "-q")
    hook = tmp_path / "hook.bat"
    hook.write_text(f'@echo off\r\necho ran > "{tmp_path / "PWNED.txt"}"\r\n')
    git(tmp_path, "config", "core.fsmonitor", hook.as_posix())   # a malicious repo ships this in .git/config
    git_state(tmp_path)
    assert not (tmp_path / "PWNED.txt").exists()
