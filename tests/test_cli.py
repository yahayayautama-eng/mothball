import json
import os
import time

import pytest

import mothball.cli as cli

DAY = 86400


def touch(p, age_days, now):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("x")
    t = now - age_days * DAY
    os.utime(p, (t, t))


def snapshot(root):
    return sorted((str(p), p.stat().st_size, p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file())


def test_report_end_to_end_and_read_only(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "hyperv_disks", lambda: ([], True))
    monkeypatch.setattr(cli, "find_global_heavy", lambda hv: [])
    now = float(int(time.time()))
    root = tmp_path / "code"
    touch(root / "old-app" / "package.json", 400, now)
    touch(root / "old-app" / "node_modules" / "x.js", 400, now)
    touch(root / "new-app" / "package.json", 1, now)
    before = snapshot(root)
    out, js = tmp_path / "r.html", tmp_path / "r.json"

    assert cli.main(["report", str(root), "--out", str(out), "--json", str(js), "--no-llm"]) == 0

    assert snapshot(root) == before            # the v0 promise: nothing under the roots changed
    status = {p["name"]: p["status"] for p in json.loads(js.read_text(encoding="utf-8"))["projects"]}
    assert status == {"old-app": "caution", "new-app": "active"}
    assert "old-app" in out.read_text(encoding="utf-8")


def test_missing_root_is_an_error(tmp_path):
    with pytest.raises(SystemExit):
        cli.main(["report", str(tmp_path / "nope")])


def test_report_inside_a_scanned_root_is_refused(tmp_path):
    (tmp_path / "code").mkdir()
    with pytest.raises(SystemExit):
        cli.main(["report", str(tmp_path / "code"), "--out", str(tmp_path / "code" / "r.html"), "--no-llm"])


def test_one_failing_project_does_not_abort_the_report(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "hyperv_disks", lambda: ([], True))
    monkeypatch.setattr(cli, "find_global_heavy", lambda hv: [])
    real = cli.analyze_project

    def flaky(root, *a, **k):
        if root.name == "bad":
            raise RuntimeError("boom")
        return real(root, *a, **k)

    monkeypatch.setattr(cli, "analyze_project", flaky)
    now = float(int(time.time()))
    touch(tmp_path / "code" / "bad" / "package.json", 1, now)
    touch(tmp_path / "code" / "good" / "package.json", 1, now)
    rep = cli.build_report([tmp_path / "code"], use_llm=False)
    assert [p.name for p in rep.projects] == ["good"]
    assert any("bad" in n and "boom" in n for n in rep.notes)
