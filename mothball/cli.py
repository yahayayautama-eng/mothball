"""mothball report: read-only scan of chosen folders -> HTML/JSON report."""
import argparse
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from mothball.discover import discover
from mothball.heavy import find_global_heavy, hyperv_disks
from mothball.project import analyze_project
from mothball.report import Report, gb, render_html, to_json
from mothball.summarize import MODEL, Summarizer, default_cache_path


def build_report(roots: list[Path], stale_days: int = 90, jobs: int = 8, use_llm: bool = True,
                 summarizer: Summarizer | None = None) -> Report:
    now = time.time()
    notes: list[str] = []
    hv, hv_ok = hyperv_disks()
    if not hv_ok:
        notes.append("Hyper-V VMs not linked: run as admin (or join Hyper-V Administrators), or Hyper-V is off.")
    running = frozenset(os.path.normcase(d.path) for d in hv if d.state == "Running")

    disc = discover(roots)
    projects = []

    def safe(root: Path):
        try:
            return analyze_project(root, now, stale_days, running)
        except Exception as exc:   # one odd folder must not cost the user the whole report
            return f"Skipped {root}: {type(exc).__name__}: {exc}"

    with ThreadPoolExecutor(max_workers=jobs) as ex:
        for i, p in enumerate(ex.map(safe, disc.projects), 1):
            if isinstance(p, str):
                notes.append(p)
                continue
            print(f"[{i}/{len(disc.projects)}] {p.name}: {gb(p.total_bytes)}", file=sys.stderr)
            projects.append(p)
    unread = sum(p.errors for p in projects)
    if unread:
        notes.append(f"{unread} files or folders could not be read, so some sizes are lower bounds.")

    if use_llm:
        summarizer = summarizer or Summarizer(default_cache_path())
        for p in projects:
            if p.status != "active":
                p.summary = summarizer.summarize(Path(p.path), p.last_active, p.git.subjects)
        summarizer.save()
        if not summarizer.available:
            notes.append(f"Summaries skipped: Ollama not reachable at 127.0.0.1:11434 (model {MODEL}).")

    inside = ({os.path.normcase(v.path) for p in projects for v in p.vdisks}
              | {os.path.normcase(v.path) for v in disc.loose_vdisks})
    heavy = [h for h in find_global_heavy(hv) if os.path.normcase(h.path) not in inside]
    return Report(now, [str(r) for r in roots], stale_days, projects, disc.loose_vdisks, heavy, notes)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="mothball",
                                 description="Read-only report of stale dev projects and the space they hold.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    rp = sub.add_parser("report", help="scan folders and write a report (moves and deletes nothing)")
    rp.add_argument("roots", nargs="+", type=Path, help="folders that contain your projects")
    rp.add_argument("--stale-days", type=int, default=90)
    rp.add_argument("--out", type=Path, default=Path("mothball-report.html"))
    rp.add_argument("--json", type=Path)
    rp.add_argument("--no-llm", action="store_true", help="skip local-LLM summaries")
    rp.add_argument("--jobs", type=int, default=8)
    a = ap.parse_args(argv)

    roots = [r.resolve() for r in a.roots]   # absolute, so disk paths match Hyper-V's
    for r in roots:
        if not r.is_dir():
            ap.error(f"not a folder: {r}")
    for f in filter(None, (a.out, a.json)):
        if any(f.resolve().is_relative_to(r) for r in roots):
            ap.error(f"{f} is inside a scanned folder; write the report somewhere else (mothball never writes there)")
    rep = build_report(roots, a.stale_days, a.jobs, not a.no_llm)
    a.out.write_text(render_html(rep), encoding="utf-8")
    if a.json:
        a.json.write_text(to_json(rep), encoding="utf-8")
    stale = [p for p in rep.projects if p.status != "active"]
    print(f"{len(stale)} stale of {len(rep.projects)} projects hold {gb(sum(p.total_bytes for p in stale))}. "
          f"Report: {a.out}")
    return 0
