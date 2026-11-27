import json

from mothball.gitinfo import GitState
from mothball.project import Project
from mothball.report import Report, git_text, render_html, to_json

GIB = 2**30


def proj(name, total, status, summary=""):
    return Project(path=f"C:\\code\\{name}", name=name, total_bytes=total, rebuildable_bytes=0,
                   vdisk_bytes=0, last_active=0.0, idle_days=200, has_lockfile=True, has_secrets=False,
                   git=GitState(), rebuildable=[], vdisks=[], status=status, reasons=[], errors=0,
                   summary=summary)


def rep(projects):
    return Report(generated=0.0, roots=["C:\\code"], stale_days=90, projects=projects,
                  loose_vdisks=[], heavy=[], notes=[])


def test_untrusted_text_is_escaped():
    out = render_html(rep([proj("<script>alert(1)</script>", 1, "ready", summary='<img src=x onerror="x()">')]))
    assert "<script>alert" not in out and "<img src=x" not in out
    assert "&lt;script&gt;" in out


def test_stale_sorted_by_size_and_active_listed_separately():
    out = render_html(rep([proj("kappa", 1 * GIB, "ready"), proj("zeta", 5 * GIB, "caution"),
                           proj("omega", 9 * GIB, "active")]))
    assert out.index("zeta") < out.index("kappa")
    assert out.index("Active projects") < out.index("omega")
    assert "6.0 GB" in out   # stale total = 5 + 1; the active 9 GB is not counted


def test_git_text():
    assert git_text(GitState()) == "not a repo"
    assert git_text(GitState(is_repo=True, status_ok=True, ahead=0, has_remote=True)) == "clean, pushed"
    assert git_text(GitState(is_repo=True, status_ok=True, dirty=2, ahead=1, has_remote=True)) == "2 changed · 1 unpushed"


def test_json_round_trip():
    data = json.loads(to_json(rep([proj("a", 1, "ready")])))
    assert data["projects"][0]["name"] == "a" and data["stale_days"] == 90
