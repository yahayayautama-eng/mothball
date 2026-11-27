# mothball

See which old dev projects, and the VMs and emulators that belong to them, are eating your disk.
Read-only: mothball moves and deletes nothing.

![mothball report, made with demo data](assets/mothball-demo.png)

## What it finds

- Projects you haven't touched in N days (default 90), with their size
- How much of each is rebuildable (`node_modules`, `.venv`, `build`, `target`, `bin/obj`…)
- VM disks inside each project (`.vhdx`, `.vmdk`, `.qcow2`, emulator `.img`) and VM disks outside any project
- Docker Desktop, WSL distro, Android emulator and Hyper-V disks: these can be compacted, not deleted
- Git risks per project: uncommitted changes, unpushed commits, no remote
- An optional one-line summary of each stale project, written by a **local** LLM (Ollama). Nothing leaves your computer.

## Install (Windows, Python 3.12+)

    pipx install git+https://github.com/yahayayautama-eng/mothball

## Use

    mothball report "$env:USERPROFILE\Desktop" "$env:USERPROFILE\Documents" --out "$env:TEMP\mothball-report.html"
    start "$env:TEMP\mothball-report.html"

Options: `--stale-days 90`, `--json report.json`, `--no-llm`, `--jobs 8`.
The report must be written outside the folders you scan.
For summaries, install Ollama and run `ollama pull qwen3:1.7b`.
Run as admin to link Hyper-V VMs to projects.

## Privacy and safety

- Reads file sizes, dates and names, git status, and the first 1,500 characters of each stale project's README.
- Never opens OneDrive online-only files, so a scan doesn't download anything.
- Runs git with repo hooks such as `core.fsmonitor` turned off, so scanning a repo can't run its code.
- Writes only the report files and `%LOCALAPPDATA%\mothball\summaries.json`.
- The only network call goes to your local Ollama at 127.0.0.1:11434.

## Coming next (if people want it)

- **Shrink:** safely compact Docker and WSL disks
- **Hibernate:** archive a whole project with its VMs to another drive, and wake it later with one click

## Licence

MIT
