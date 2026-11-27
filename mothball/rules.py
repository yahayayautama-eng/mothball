"""Fixed rules. Rules decide every label; the LLM never does."""
import os
from pathlib import Path

# A folder holding any of these is a project root.
MARKER_FILES = ("package.json", "pyproject.toml", "requirements.txt", "Cargo.toml", "go.mod",
                "build.gradle", "build.gradle.kts", "pom.xml")
MARKER_DIRS = (".git",)
MARKER_GLOBS = ("*.sln", "*.csproj")

# Folder name -> project kinds (of the folder's parent) where that name is build output.
# None = rebuildable next to any kind of project.
REBUILDABLE: dict[str, frozenset[str] | None] = {
    "node_modules": None, ".venv": None, "venv": None, "__pycache__": None,
    ".pytest_cache": None, ".mypy_cache": None, ".ruff_cache": None,
    ".next": None, ".nuxt": None, ".turbo": None, ".parcel-cache": None, ".gradle": None,
    "dist": frozenset({"node", "python"}),
    "build": frozenset({"node", "python", "gradle"}),
    ".cxx": frozenset({"gradle"}),
    "target": frozenset({"rust", "maven"}),
    "bin": frozenset({"dotnet"}),
    "obj": frozenset({"dotnet"}),
}

VDISK_EXT = frozenset({".vhdx", ".vhd", ".avhdx", ".vmdk", ".qcow2", ".vdi", ".img", ".ova"})  # no .iso: installer media
VDISK_MIN = 100 * 2**20   # smaller .img files are ordinary files, not disk images

LOCKFILES = ("package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lockb", "uv.lock",
             "poetry.lock", "Pipfile.lock", "Cargo.lock", "go.sum", "gradle.lockfile",
             "packages.lock.json")

_SECRET_OK = {".env.example", ".env.sample", ".env.template"}


def project_kinds(root: Path) -> set[str]:
    kinds = set()
    if (root / "package.json").exists():
        kinds.add("node")
    if (root / "pyproject.toml").exists() or (root / "requirements.txt").exists():
        kinds.add("python")
    if (root / "Cargo.toml").exists():
        kinds.add("rust")
    if (root / "pom.xml").exists():
        kinds.add("maven")
    if (root / "build.gradle").exists() or (root / "build.gradle.kts").exists():
        kinds.add("gradle")
    if (root / "go.mod").exists():
        kinds.add("go")
    if next(root.glob("*.sln"), None) or next(root.glob("*.csproj"), None):
        kinds.add("dotnet")
    return kinds


def is_rebuildable(name: str, parent: Path) -> bool:
    if name not in REBUILDABLE:
        return False
    kinds = REBUILDABLE[name]
    return kinds is None or bool(kinds & project_kinds(parent))


def is_vdisk_name(name: str) -> bool:
    return os.path.splitext(name)[1].lower() in VDISK_EXT


def has_lockfile(root: Path) -> bool:
    return any((root / n).exists() for n in LOCKFILES)


def has_secrets(root: Path) -> bool:
    try:
        names = os.listdir(root)
    except OSError:
        return False
    return any(n.lower().startswith(".env") and n.lower() not in _SECRET_OK for n in names)
