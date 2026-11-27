"""Read-only git facts. GIT_OPTIONAL_LOCKS=0 stops `git status` from rewriting .git/index."""
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

# A scanned repo's own .git/config can name programs that git runs during status/log.
# Override the ones these commands use, so scanning an untrusted repo never runs its code.
SAFE_CONFIG = ("-c", "core.fsmonitor=false", "-c", "log.showSignature=false")


@dataclass
class GitState:
    is_repo: bool = False
    status_ok: bool = False          # False = status could not be read (timeout, dubious ownership…)
    dirty: int = 0                   # changed + untracked entries
    ahead: int | None = None         # commits not on upstream; None = no upstream branch
    has_remote: bool = False
    last_commit: float | None = None # epoch seconds
    subjects: list[str] = field(default_factory=list)   # last 5 commit subjects, newest first


def _git(root: Path, *args: str) -> str | None:
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    try:
        r = subprocess.run(["git", *SAFE_CONFIG, "-C", str(root), *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=30, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def parse_status(text: str) -> tuple[int, int | None]:
    """Parse `git status --porcelain=v2 --branch` into (dirty, ahead)."""
    dirty, ahead = 0, None
    for line in text.splitlines():
        if line.startswith("# branch.ab "):
            ahead = int(line.split()[2].lstrip("+"))
        elif line and not line.startswith("#"):
            dirty += 1
    return dirty, ahead


def git_state(root: Path) -> GitState:
    if not (root / ".git").exists():
        return GitState()
    st = GitState(is_repo=True)
    out = _git(root, "status", "--porcelain=v2", "--branch")
    if out is not None:
        st.status_ok = True
        st.dirty, st.ahead = parse_status(out)
    st.has_remote = bool((_git(root, "remote") or "").strip())
    log = _git(root, "log", "-5", "--format=%ct%x09%s")
    if log:
        rows = [line.split("\t", 1) for line in log.splitlines() if "\t" in line]
        if rows:
            st.last_commit = float(rows[0][0])
            st.subjects = [s for _, s in rows]
    return st
