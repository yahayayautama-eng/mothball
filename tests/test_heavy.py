import json
import subprocess
from pathlib import Path

from mothball.heavy import (HyperVDisk, avd_items, docker_disks, find_global_heavy, hyperv_disks,
                           parse_hyperv_json, parse_lxss)


def touch(p: Path, n=1):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x" * n)


def test_parse_hyperv_single_object_and_list():
    one = json.dumps({"VMName": "qa", "State": "Off", "Path": r"C:\vm\qa.vhdx"})
    assert parse_hyperv_json(one) == [HyperVDisk("qa", "Off", r"C:\vm\qa.vhdx")]
    many = json.dumps([{"VMName": "a", "State": "Running", "Path": "x.vhdx"},
                       {"VMName": "b", "State": "Off", "Path": None}])
    assert parse_hyperv_json(many) == [HyperVDisk("a", "Running", "x.vhdx")]
    assert parse_hyperv_json("") == []


def test_hyperv_unavailable_returns_not_ok():
    fake = lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "Get-VM: not recognized")
    assert hyperv_disks(run=fake) == ([], False)


def test_parse_lxss_strips_long_path_prefix():
    rows = parse_lxss([{"DistributionName": "Ubuntu", "BasePath": "\\\\?\\C:\\wsl\\Ubuntu"},
                       {"BasePath": "C:\\x"}])
    assert rows == [("Ubuntu", "C:\\wsl\\Ubuntu\\ext4.vhdx")]


def test_docker_disk_found(tmp_path):
    touch(tmp_path / "Docker" / "wsl" / "disk" / "docker_data.vhdx", 7)
    assert [(i.kind, i.size) for i in docker_disks(tmp_path)] == [("docker", 7)]


def test_avd_sizes(tmp_path):
    touch(tmp_path / "Pixel.avd" / "userdata-qemu.img", 9)
    touch(tmp_path / "Pixel.ini")
    assert [(i.name, i.size) for i in avd_items(tmp_path)] == [("Pixel", 9)]


def test_global_heavy_dedupes_same_disk(tmp_path):
    disk = tmp_path / "Docker" / "wsl" / "data" / "ext4.vhdx"
    touch(disk, 5)
    lxss = [{"DistributionName": "docker-desktop-data", "BasePath": str(disk.parent)}]
    items = find_global_heavy([], localappdata=tmp_path, avd_home=tmp_path / "none", lxss=lxss)
    assert len(items) == 1
