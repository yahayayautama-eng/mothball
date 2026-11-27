"""Static HTML + JSON report. Every untrusted string goes through html.escape."""
import dataclasses
import html
import json
import time
from dataclasses import dataclass
from pathlib import Path

from mothball.gitinfo import GitState
from mothball.heavy import HeavyItem
from mothball.project import Project
from mothball.walk import VDisk

CSS = """body{font:14px/1.45 system-ui,'Segoe UI',sans-serif;margin:24px auto;max-width:1200px;padding:0 16px;color:#1d1d1f;background:#fafafa}
h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:28px 0 8px}
.kpis{display:flex;gap:12px;flex-wrap:wrap;margin:16px 0}.kpi{background:#fff;border:1px solid #ddd;border-radius:8px;padding:10px 14px}
.kpi b{display:block;font-size:20px}table{border-collapse:collapse;width:100%;background:#fff}
th,td{border-bottom:1px solid #e5e5e5;padding:6px 8px;text-align:left;vertical-align:top}th{font-weight:600;background:#f2f2f2}
td.n{text-align:right;white-space:nowrap}small{color:#666;word-break:break-all}.path{display:block}.sum{color:#333;font-style:italic}
.ready{color:#106b21}.caution{color:#8a5300}.active{color:#666}ul{margin:4px 0 0 16px;padding:0}
@media(prefers-color-scheme:dark){body{background:#161616;color:#eee}.kpi,table{background:#1f1f1f;border-color:#333}
th{background:#262626}th,td{border-color:#333}small{color:#aaa}.sum{color:#ccc}.ready{color:#6fd389}.caution{color:#f0b35a}}"""

HEAD = ("<tr><th>Project</th><th>Idle</th><th>Size</th><th>Rebuildable</th><th>VM / disk images</th>"
        "<th>Git</th><th>Lockfile</th><th>.env</th><th>Status</th></tr>")


@dataclass
class Report:
    generated: float
    roots: list[str]
    stale_days: int
    projects: list[Project]
    loose_vdisks: list[VDisk]
    heavy: list[HeavyItem]
    notes: list[str]


def gb(n: int) -> str:
    return f"{n / 2**30:.1f} GB"


def count(n: int, noun: str) -> str:
    return f"{n} {noun}" if n == 1 else f"{n} {noun}s"


def day(ts: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(ts)) if ts else "never"


def git_text(g: GitState) -> str:
    if not g.is_repo:
        return "not a repo"
    if not g.status_ok:
        return "unreadable"
    bits = []
    if g.dirty:
        bits.append(f"{g.dirty} changed")
    if g.ahead:
        bits.append(f"{g.ahead} unpushed")
    if not g.has_remote:
        bits.append("no remote")
    elif g.ahead is None:
        bits.append("no upstream")
    return " · ".join(bits) or "clean, pushed"


def _project_row(p: Project) -> str:
    e = html.escape
    summary = f'<div class="sum">{e(p.summary)}</div>' if p.summary else ""
    disks = "<br>".join(f"{e(Path(v.path).name)} {gb(v.size)}" for v in p.vdisks[:5]) or "—"
    reasons = "".join(f"<li>{e(r)}</li>" for r in p.reasons)
    return (f"<tr><td><b>{e(p.name)}</b>{summary}<small class=path>{e(p.path)}</small></td>"
            f"<td class=n>{p.idle_days} d<br><small>{day(p.last_active)}</small></td>"
            f"<td class=n>{gb(p.total_bytes)}</td><td class=n>{gb(p.rebuildable_bytes)}</td>"
            f"<td>{disks}</td><td>{e(git_text(p.git))}</td>"
            f"<td>{'yes' if p.has_lockfile else 'no'}</td><td>{'yes' if p.has_secrets else 'no'}</td>"
            f"<td class={p.status}>{p.status}<ul>{reasons}</ul></td></tr>")


def render_html(r: Report) -> str:
    e = html.escape
    stale = sorted((p for p in r.projects if p.status != "active"), key=lambda p: -p.total_bytes)
    active = sorted((p for p in r.projects if p.status == "active"), key=lambda p: -p.total_bytes)

    def kpi(value: str, label: str) -> str:
        return f'<div class="kpi"><b>{value}</b>{e(label)}</div>'

    parts = [
        "<!doctype html><html lang=en><meta charset=utf-8>",
        "<meta name=viewport content='width=device-width,initial-scale=1'>",
        f"<title>mothball report</title><style>{CSS}</style><body>",
        "<h1>Stale projects and the space they hold</h1>",
        f"<small>Scanned {e(', '.join(r.roots))} on {day(r.generated)} · stale = idle {r.stale_days}+ days</small>",
        '<div class="kpis">',
        kpi(gb(sum(p.total_bytes for p in stale)), f"in {count(len(stale), 'stale project')}"),
        kpi(gb(sum(p.rebuildable_bytes for p in stale)), "of that is rebuildable (node_modules, .venv, build…)"),
        kpi(gb(sum(v.size for v in r.loose_vdisks)), f"in {count(len(r.loose_vdisks), 'VM disk')} outside any project"),
        kpi(gb(sum(h.size for h in r.heavy)), f"in {count(len(r.heavy), 'Docker / WSL / emulator / Hyper-V disk')}"),
        "</div>",
        f"<h2>Stale projects ({len(stale)})</h2><table>{HEAD}{''.join(map(_project_row, stale))}</table>",
    ]
    if r.loose_vdisks:
        rows = "".join(f"<tr><td><small>{e(v.path)}</small></td><td class=n>{gb(v.size)}</td>"
                       f"<td>{day(v.mtime)}</td></tr>" for v in r.loose_vdisks)
        parts.append("<h2>VM disks outside any project</h2>"
                     f"<table><tr><th>Path</th><th>Size</th><th>Modified</th></tr>{rows}</table>")
    if r.heavy:
        rows = "".join(f"<tr><td>{e(h.kind)}</td><td>{e(h.name)} {e(h.state)}</td><td><small>{e(h.path)}</small></td>"
                       f"<td class=n>{gb(h.size)}</td><td>{day(h.mtime)}</td></tr>" for h in r.heavy)
        parts.append("<h2>Docker, WSL, emulator and Hyper-V disks</h2>"
                     "<p>Shrink candidates: these can be compacted, never deleted.</p>"
                     f"<table><tr><th>Kind</th><th>Name</th><th>Path</th><th>Size</th><th>Modified</th></tr>{rows}</table>")
    parts.append(f"<h2>Active projects ({len(active)})</h2><table>{HEAD}{''.join(map(_project_row, active))}</table>")
    if r.notes:
        parts.append("<h2>Notes</h2><ul>" + "".join(f"<li>{e(n)}</li>" for n in r.notes) + "</ul>")
    parts.append("<p><small>Generated locally by mothball. Read-only: nothing was moved or deleted. "
                 "No data left this computer.</small></p></body></html>")
    return "".join(parts)


def to_json(r: Report) -> str:
    return json.dumps(dataclasses.asdict(r), indent=1)
