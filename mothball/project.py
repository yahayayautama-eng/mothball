"""Per-project facts and hibernate-readiness. Rules decide; nothing here calls the LLM."""
import os
from dataclasses import dataclass, field
from pathlib import Path

from mothball.gitinfo import GitState, git_state
from mothball.rules import VDISK_MIN, has_lockfile, has_secrets, is_rebuildable, is_vdisk_name
from mothball.walk import DirStats, VDisk, dir_stats, is_cloud_only

DAY = 86400


@dataclass
class ProjectScan:
    source: DirStats = field(default_factory=DirStats)    # everything except the three below
    git_dir: DirStats = field(default_factory=DirStats)
    rebuildable: list[tuple[str, DirStats]] = field(default_factory=list)
    vdisks: list[VDisk] = field(default_factory=list)


@dataclass
class Project:
    path: str
    name: str
    total_bytes: int
    rebuildable_bytes: int
    vdisk_bytes: int
    last_active: float
    idle_days: int
    has_lockfile: bool
    has_secrets: bool
    git: GitState
    rebuildable: list[tuple[str, int]]
    vdisks: list[VDisk]
    status: str            # "active" | "ready" | "caution"
    reasons: list[str]
    errors: int
    summary: str = ""


def scan_project(root: Path, vdisk_min: int = VDISK_MIN) -> ProjectScan:
    scan = ProjectScan()
    stack = [str(root)]
    while stack:
        cur = stack.pop()
        try:
            with os.scandir(cur) as it:
                entries = list(it)
        except OSError:
            scan.source.errors += 1
            continue
        for e in entries:
            try:
                if e.is_symlink() or e.is_junction():
                    continue
                if e.is_dir(follow_symlinks=False):
                    if e.name == ".git":
                        scan.git_dir.add(dir_stats(e.path))
                    elif is_rebuildable(e.name, Path(cur)):
                        scan.rebuildable.append((e.path, dir_stats(e.path)))
                    else:
                        stack.append(e.path)
                elif e.is_file(follow_symlinks=False):
                    s = e.stat(follow_symlinks=False)
                    if is_vdisk_name(e.name) and s.st_size >= vdisk_min:
                        scan.vdisks.append(VDisk(e.path, s.st_size, s.st_mtime))
                    else:
                        if not is_cloud_only(s):   # online-only OneDrive file: 0 bytes on disk
                            scan.source.size += s.st_size
                        scan.source.files += 1
                        scan.source.newest_mtime = max(scan.source.newest_mtime, s.st_mtime)
            except OSError:
                scan.source.errors += 1
    return scan


def readiness(idle_days: int, stale_days: int, git: GitState, running_vdisks: int) -> tuple[str, list[str]]:
    if idle_days < stale_days:
        return "active", []
    reasons: list[str] = []
    if not git.is_repo:
        reasons.append("not a git repo: no remote copy exists")
    else:
        if not git.status_ok:
            reasons.append("git status unreadable")
        if git.dirty:
            reasons.append(f"{git.dirty} uncommitted changes")
        if git.ahead:
            reasons.append(f"{git.ahead} unpushed commits")
        if not git.has_remote:
            reasons.append("no git remote")
        elif git.ahead is None and git.status_ok:
            reasons.append("branch has no upstream: commits may not be pushed")
    if running_vdisks:
        reasons.append(f"{running_vdisks} VM disk(s) attached to a running Hyper-V VM")
    return ("caution" if reasons else "ready"), reasons


def analyze_project(root: Path, now: float, stale_days: int,
                    running_disks: frozenset[str] = frozenset(), vdisk_min: int = VDISK_MIN) -> Project:
    scan = scan_project(root, vdisk_min)
    git = git_state(root)
    rebuild_bytes = sum(s.size for _, s in scan.rebuildable)
    vdisk_bytes = sum(v.size for v in scan.vdisks)
    last_active = max([scan.source.newest_mtime, git.last_commit or 0.0] + [v.mtime for v in scan.vdisks])
    idle_days = max(0, int((now - last_active) // DAY)) if last_active else 99_999
    running = sum(1 for v in scan.vdisks if os.path.normcase(v.path) in running_disks)
    status, reasons = readiness(idle_days, stale_days, git, running)
    return Project(
        path=str(root), name=root.name,
        total_bytes=scan.source.size + scan.git_dir.size + rebuild_bytes + vdisk_bytes,
        rebuildable_bytes=rebuild_bytes, vdisk_bytes=vdisk_bytes,
        last_active=last_active, idle_days=idle_days,
        has_lockfile=has_lockfile(root), has_secrets=has_secrets(root), git=git,
        rebuildable=sorted(((p, s.size) for p, s in scan.rebuildable), key=lambda x: -x[1]),
        vdisks=sorted(scan.vdisks, key=lambda v: -v.size),
        status=status, reasons=reasons,
        errors=scan.source.errors + scan.git_dir.errors + sum(s.errors for _, s in scan.rebuildable),
    )
