"""Docker / WSL / Android emulator / Hyper-V disks: Shrink candidates. Read-only."""
import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from mothball.walk import dir_stats

LXSS = r"Software\Microsoft\Windows\CurrentVersion\Lxss"
DOCKER_RELS = (r"Docker\wsl\disk\docker_data.vhdx", r"Docker\wsl\data\ext4.vhdx")
# No double quotes inside: they survive CreateProcess quoting badly.
HYPERV_PS = ("$ErrorActionPreference='Stop'; Get-VM | ForEach-Object { $vm=$_; "
             "Get-VMHardDiskDrive -VM $vm | ForEach-Object { [pscustomobject]@{VMName=$vm.Name; "
             "State=[string]$vm.State; Path=$_.Path} } } | ConvertTo-Json -Compress")


@dataclass
class HeavyItem:
    kind: str     # "docker" | "wsl" | "avd" | "hyperv"
    name: str
    path: str
    size: int
    mtime: float
    state: str = ""


@dataclass
class HyperVDisk:
    vm: str
    state: str
    path: str


def _file_item(kind: str, name: str, path: Path) -> HeavyItem | None:
    try:
        s = path.stat()
    except OSError:
        return None
    return HeavyItem(kind, name, str(path), s.st_size, s.st_mtime)


def docker_disks(localappdata: Path) -> list[HeavyItem]:
    items = [_file_item("docker", "Docker Desktop data", localappdata / rel) for rel in DOCKER_RELS]
    return [i for i in items if i]


def parse_lxss(entries: list[dict]) -> list[tuple[str, str]]:
    out = []
    for d in entries:
        base = d.get("BasePath", "")
        if base.startswith("\\\\?\\"):
            base = base[4:]
        if d.get("DistributionName") and base:
            out.append((d["DistributionName"], os.path.join(base, "ext4.vhdx")))
    return out


def read_lxss() -> list[dict]:
    import winreg
    out: list[dict] = []
    try:
        root = winreg.OpenKey(winreg.HKEY_CURRENT_USER, LXSS)
    except OSError:
        return out
    with root:
        i = 0
        while True:
            try:
                sub = winreg.EnumKey(root, i)
            except OSError:
                break
            i += 1
            with winreg.OpenKey(root, sub) as k:
                d = {}
                for name in ("DistributionName", "BasePath"):
                    try:
                        d[name] = winreg.QueryValueEx(k, name)[0]
                    except OSError:
                        pass
                out.append(d)
    return out


def wsl_disks(entries: list[dict] | None = None) -> list[HeavyItem]:
    entries = read_lxss() if entries is None else entries
    items = [_file_item("wsl", name, Path(p)) for name, p in parse_lxss(entries)]
    return [i for i in items if i]


def avd_items(avd_home: Path) -> list[HeavyItem]:
    try:
        entries = list(os.scandir(avd_home))
    except OSError:
        return []
    out = []
    for e in entries:
        if e.is_dir(follow_symlinks=False) and e.name.endswith(".avd"):
            st = dir_stats(e.path)
            out.append(HeavyItem("avd", e.name[:-4], e.path, st.size, st.newest_mtime))
    return out


def parse_hyperv_json(text: str) -> list[HyperVDisk]:
    text = text.strip()
    if not text:
        return []
    data = json.loads(text)
    if isinstance(data, dict):          # ConvertTo-Json emits an object, not a list, for one VM disk
        data = [data]
    return [HyperVDisk(d.get("VMName", ""), d.get("State", ""), d["Path"]) for d in data if d.get("Path")]


def hyperv_disks(run=subprocess.run) -> tuple[list[HyperVDisk], bool]:
    try:
        r = run(["powershell", "-NoProfile", "-NonInteractive", "-Command", HYPERV_PS],
                capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return [], False
    if r.returncode != 0:
        return [], False
    try:
        return parse_hyperv_json(r.stdout), True
    except ValueError:
        return [], False


def find_global_heavy(hyperv: list[HyperVDisk], localappdata: Path | None = None,
                      avd_home: Path | None = None, lxss: list[dict] | None = None) -> list[HeavyItem]:
    localappdata = localappdata or Path(os.environ.get("LOCALAPPDATA", ""))
    avd_home = avd_home or Path(os.environ.get("ANDROID_AVD_HOME") or Path.home() / ".android" / "avd")
    items = docker_disks(localappdata) + wsl_disks(lxss) + avd_items(avd_home)
    for d in hyperv:
        it = _file_item("hyperv", d.vm, Path(d.path))
        if it:
            it.state = d.state
            items.append(it)
    seen: set[str] = set()
    out = []
    for it in sorted(items, key=lambda i: -i.size):   # stable: docker entries win ties over wsl
        key = os.path.normcase(it.path)
        if key not in seen:
            seen.add(key)
            out.append(it)
    return out
