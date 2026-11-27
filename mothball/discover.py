"""Find project roots and loose VM disks under user-chosen folders. Read-only."""
import os
from dataclasses import dataclass
from pathlib import Path

from mothball.rules import MARKER_DIRS, MARKER_FILES, MARKER_GLOBS, REBUILDABLE, VDISK_MIN, is_vdisk_name
from mothball.walk import VDisk


@dataclass
class Discovery:
    projects: list[Path]
    loose_vdisks: list[VDisk]   # disk images not inside any project, largest first


def is_project_root(d: Path) -> bool:
    if any((d / m).exists() for m in MARKER_FILES + MARKER_DIRS):
        return True
    return any(next(d.glob(g), None) is not None for g in MARKER_GLOBS)


def discover(roots: list[Path], max_depth: int = 6, vdisk_min: int = VDISK_MIN) -> Discovery:
    """Outermost project roots (never descends into a found project) plus loose disk images."""
    projects: list[Path] = []
    loose: list[VDisk] = []
    seen: set[str] = set()
    stack = [(Path(r), 0) for r in roots]
    while stack:
        d, depth = stack.pop()
        key = os.path.normcase(str(d))
        if key in seen:
            continue
        seen.add(key)
        if is_project_root(d):
            projects.append(d)
            continue
        try:
            with os.scandir(d) as it:
                entries = list(it)
        except OSError:
            continue
        for e in entries:
            try:
                if e.is_symlink() or e.is_junction():
                    continue
                if e.is_dir(follow_symlinks=False):
                    if depth < max_depth and not e.name.startswith(".") and e.name not in REBUILDABLE:
                        stack.append((Path(e.path), depth + 1))
                elif is_vdisk_name(e.name):
                    s = e.stat(follow_symlinks=False)
                    if s.st_size >= vdisk_min:
                        loose.append(VDisk(e.path, s.st_size, s.st_mtime))
            except OSError:
                continue
    return Discovery(sorted(projects), sorted(loose, key=lambda v: -v.size))
