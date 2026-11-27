from pathlib import Path

from mothball.rules import has_lockfile, has_secrets, is_rebuildable, is_vdisk_name, project_kinds


def touch(p: Path, text=""):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def test_node_modules_is_rebuildable_anywhere(tmp_path):
    assert is_rebuildable("node_modules", tmp_path)


def test_bin_is_rebuildable_only_next_to_dotnet_project(tmp_path):
    touch(tmp_path / "svc" / "svc.csproj")
    touch(tmp_path / "tool" / "package.json", "{}")
    assert is_rebuildable("bin", tmp_path / "svc")
    assert not is_rebuildable("bin", tmp_path / "tool")   # a node bin/ folder holds scripts


def test_target_needs_cargo_or_maven(tmp_path):
    assert not is_rebuildable("target", tmp_path)
    touch(tmp_path / "Cargo.toml")
    assert is_rebuildable("target", tmp_path)


def test_source_folders_are_never_rebuildable(tmp_path):
    touch(tmp_path / "package.json", "{}")
    assert not is_rebuildable("src", tmp_path)


def test_vdisk_names_are_case_insensitive():
    assert is_vdisk_name("System.VHDX")
    assert is_vdisk_name("userdata-qemu.img")
    assert not is_vdisk_name("notes.txt")
    assert not is_vdisk_name("Win11_25H2.iso")   # installer media, not a VM disk


def test_lockfile(tmp_path):
    assert not has_lockfile(tmp_path)
    touch(tmp_path / "uv.lock")
    assert has_lockfile(tmp_path)


def test_env_example_is_not_a_secret(tmp_path):
    touch(tmp_path / ".env.example")
    assert not has_secrets(tmp_path)
    touch(tmp_path / ".env.local")
    assert has_secrets(tmp_path)


def test_project_kinds(tmp_path):
    touch(tmp_path / "package.json", "{}")
    touch(tmp_path / "build.gradle")
    assert project_kinds(tmp_path) == {"node", "gradle"}
