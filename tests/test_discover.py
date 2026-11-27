from pathlib import Path

from mothball.discover import discover


def touch(p: Path, n=1):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x" * n)


def test_finds_outermost_projects_only(tmp_path):
    touch(tmp_path / "mono" / "package.json")
    touch(tmp_path / "mono" / "apps" / "api" / "package.json")
    touch(tmp_path / "group" / "tool" / "Cargo.toml")
    assert discover([tmp_path]).projects == sorted([tmp_path / "mono", tmp_path / "group" / "tool"])


def test_git_folder_marks_project(tmp_path):
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    assert discover([tmp_path]).projects == [tmp_path / "repo"]


def test_does_not_walk_node_modules_or_dot_dirs(tmp_path):
    touch(tmp_path / "node_modules" / "pkg" / "package.json")
    touch(tmp_path / ".hidden" / "x" / "package.json")
    assert discover([tmp_path]).projects == []


def test_loose_vdisks_outside_projects(tmp_path):
    touch(tmp_path / "Virtual Machines" / "srv" / "disk.vmdk", 50)
    touch(tmp_path / "Virtual Machines" / "srv" / "tiny.vmdk", 5)
    d = discover([tmp_path], vdisk_min=10)
    assert [Path(v.path).name for v in d.loose_vdisks] == ["disk.vmdk"]


def test_max_depth(tmp_path):
    touch(tmp_path / "a" / "b" / "c" / "package.json")
    assert discover([tmp_path], max_depth=2).projects == []
    assert discover([tmp_path], max_depth=3).projects == [tmp_path / "a" / "b" / "c"]
