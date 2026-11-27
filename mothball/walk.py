"""Directory walking. Read-only: this module never writes, moves or deletes."""
import os
from dataclasses import dataclass


@dataclass
class DirStats:
    size: int = 0              # bytes of regular files
    files: int = 0
    newest_mtime: float = 0.0  # newest file mtime, epoch seconds; 0.0 if no files
    errors: int = 0            # entries that could not be read

    def add(self, other: "DirStats") -> None:
        self.size += other.size
        self.files += other.files
        self.newest_mtime = max(self.newest_mtime, other.newest_mtime)
        self.errors += other.errors


@dataclass
class VDisk:
    path: str
    size: int
    mtime: float


# OneDrive / Files On-Demand placeholders: data lives in the cloud, opening the file downloads it.
_CLOUD_ATTRS = 0x1000 | 0x40000 | 0x400000   # OFFLINE | RECALL_ON_OPEN | RECALL_ON_DATA_ACCESS


def is_cloud_only(st) -> bool:
    return bool(getattr(st, "st_file_attributes", 0) & _CLOUD_ATTRS)


def _long(path: str) -> str:
    """\\\\?\\ prefix so paths over 260 chars work even when LongPathsEnabled is off."""
    if os.name != "nt" or path.startswith("\\\\"):
        return path
    return "\\\\?\\" + os.path.abspath(path)


def dir_stats(path: str, skip_names: frozenset[str] = frozenset()) -> DirStats:
    """Size, file count and newest mtime under path. Cloud-only files add mtime but no bytes.
    Never follows symlinks or junctions; skips directories whose name is in skip_names."""
    st = DirStats()
    stack = [_long(path)]
    while stack:
        cur = stack.pop()
        try:
            with os.scandir(cur) as it:
                entries = list(it)
        except OSError:
            st.errors += 1
            continue
        for e in entries:
            try:
                if e.is_symlink() or e.is_junction():
                    continue
                if e.is_dir(follow_symlinks=False):
                    if e.name not in skip_names:
                        stack.append(e.path)
                elif e.is_file(follow_symlinks=False):
                    s = e.stat(follow_symlinks=False)
                    if not is_cloud_only(s):
                        st.size += s.st_size
                    st.files += 1
                    st.newest_mtime = max(st.newest_mtime, s.st_mtime)
            except OSError:
                st.errors += 1
    return st
