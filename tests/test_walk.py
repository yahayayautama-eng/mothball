import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

from mothball.walk import dir_stats, is_cloud_only


def write(p, n, mtime=None):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x" * n)
    if mtime is not None:
        os.utime(p, (mtime, mtime))


def test_counts_size_files_and_newest_mtime(tmp_path):
    write(tmp_path / "a.txt", 10, mtime=1_000_000)
    write(tmp_path / "sub" / "b.txt", 5, mtime=2_000_000)
    st = dir_stats(str(tmp_path))
    assert (st.size, st.files, st.newest_mtime) == (15, 2, 2_000_000)


def test_skip_names_excludes_whole_dir(tmp_path):
    write(tmp_path / "src" / "a.py", 3)
    write(tmp_path / "node_modules" / "big.js", 100)
    assert dir_stats(str(tmp_path), frozenset({"node_modules"})).size == 3


def test_empty_dir(tmp_path):
    st = dir_stats(str(tmp_path))
    assert (st.size, st.files, st.newest_mtime, st.errors) == (0, 0, 0.0, 0)


def test_missing_path_counts_error(tmp_path):
    st = dir_stats(str(tmp_path / "nope"))
    assert (st.size, st.errors) == (0, 1)


@pytest.mark.skipif(sys.platform != "win32", reason="junctions are Windows-only")
def test_junctions_are_not_followed(tmp_path):
    write(tmp_path / "real" / "f.bin", 50)
    subprocess.run(["cmd", "/c", "mklink", "/J", str(tmp_path / "link"), str(tmp_path / "real")],
                   check=True, capture_output=True)
    assert dir_stats(str(tmp_path)).size == 50   # counted once, not twice


@pytest.mark.skipif(sys.platform != "win32", reason="MAX_PATH is a Windows limit")
def test_paths_over_260_chars_are_counted(tmp_path):
    deep = "\\\\?\\" + str(tmp_path) + ("\\" + "d" * 50) * 6          # > 300 characters
    os.makedirs(deep)
    with open(deep + "\\f.bin", "wb") as f:
        f.write(b"x" * 7)
    st = dir_stats(str(tmp_path))
    assert (st.size, st.errors) == (7, 0)


def test_cloud_only_placeholders_are_detected():
    assert is_cloud_only(SimpleNamespace(st_file_attributes=0x400000))   # RECALL_ON_DATA_ACCESS
    assert is_cloud_only(SimpleNamespace(st_file_attributes=0x40000))    # RECALL_ON_OPEN
    assert not is_cloud_only(SimpleNamespace(st_file_attributes=0x20))   # ARCHIVE: ordinary file
    assert not is_cloud_only(SimpleNamespace())                          # non-Windows stat
