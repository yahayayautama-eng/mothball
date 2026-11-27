import os
import time
from pathlib import Path

from mothball.gitinfo import GitState
from mothball.project import analyze_project, readiness, scan_project

DAY = 86400
NOW = float(int(time.time()))   # whole seconds, so NTFS mtimes round-trip exactly


def touch(p: Path, n=1, age_days=0):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x" * n)
    t = NOW - age_days * DAY
    os.utime(p, (t, t))


def test_scan_splits_source_rebuildable_and_vdisks(tmp_path):
    touch(tmp_path / "package.json", 10)
    touch(tmp_path / "src" / "a.js", 20)
    touch(tmp_path / "node_modules" / "x.js", 300)
    touch(tmp_path / "apps" / "api" / "node_modules" / "y.js", 400)
    touch(tmp_path / "vm" / "qa.vhdx", 50)
    s = scan_project(tmp_path, vdisk_min=40)
    assert s.source.size == 30
    assert sorted(st.size for _, st in s.rebuildable) == [300, 400]
    assert [Path(v.path).name for v in s.vdisks] == ["qa.vhdx"]


def test_total_counts_every_byte(tmp_path):
    touch(tmp_path / "package.json", 10)
    touch(tmp_path / "node_modules" / "x.js", 300)
    touch(tmp_path / "qa.vhdx", 50)
    p = analyze_project(tmp_path, NOW, stale_days=90, vdisk_min=40)
    assert (p.total_bytes, p.rebuildable_bytes, p.vdisk_bytes) == (360, 300, 50)


def test_rebuildable_files_do_not_count_as_activity(tmp_path):
    touch(tmp_path / "package.json", age_days=400)
    touch(tmp_path / "node_modules" / "fresh.js", age_days=0)
    p = analyze_project(tmp_path, NOW, stale_days=90)
    assert p.idle_days == 400 and p.status != "active"


def test_vm_disk_use_counts_as_activity(tmp_path):
    touch(tmp_path / "package.json", age_days=400)
    touch(tmp_path / "qa.vhdx", 50, age_days=3)
    p = analyze_project(tmp_path, NOW, stale_days=90, vdisk_min=40)
    assert p.idle_days == 3 and p.status == "active"


def test_running_vm_disk_is_a_caution(tmp_path):
    touch(tmp_path / "package.json", age_days=400)
    touch(tmp_path / "qa.vhdx", 50, age_days=400)
    running = frozenset({os.path.normcase(str(tmp_path / "qa.vhdx"))})
    p = analyze_project(tmp_path, NOW, stale_days=90, running_disks=running, vdisk_min=40)
    assert "1 VM disk(s) attached to a running Hyper-V VM" in p.reasons


def test_readiness_rules():
    clean = GitState(is_repo=True, status_ok=True, dirty=0, ahead=0, has_remote=True)
    assert readiness(10, 90, clean, 0) == ("active", [])
    assert readiness(200, 90, clean, 0) == ("ready", [])
    dirty = GitState(is_repo=True, status_ok=True, dirty=3, ahead=2, has_remote=True)
    assert readiness(200, 90, dirty, 0) == ("caution", ["3 uncommitted changes", "2 unpushed commits"])
    assert readiness(200, 90, GitState(), 0) == ("caution", ["not a git repo: no remote copy exists"])
    no_upstream = GitState(is_repo=True, status_ok=True, ahead=None, has_remote=True)
    assert readiness(200, 90, no_upstream, 0)[1] == ["branch has no upstream: commits may not be pushed"]
    unreadable = GitState(is_repo=True, status_ok=False, has_remote=True, ahead=0)
    assert readiness(200, 90, unreadable, 0)[1] == ["git status unreadable"]
