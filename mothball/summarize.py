"""One-line project summaries from a local LLM. Display text only: never used in a decision."""
import json
import os
import re
import urllib.request
from pathlib import Path

from mothball.walk import is_cloud_only

OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
MODEL = "qwen3:1.7b"
README_NAMES = ("README.md", "README.rst", "README.txt", "README")


def build_prompt(name: str, readme: str, files: list[str], subjects: list[str]) -> str:
    return ("Say in one sentence (max 25 words) what this software project is. "
            "Describe it only; give no advice about deleting or keeping it.\n\n"
            f"Folder name: {name}\n"
            f"Top-level files: {', '.join(files[:40])}\n"
            f"Recent commits: {' | '.join(subjects[:5]) or 'none'}\n"
            f"README excerpt:\n{readme[:1500]}")


def read_context(root: Path) -> tuple[str, list[str]]:
    readme = ""
    for n in README_NAMES:
        p = root / n
        if p.is_file():
            try:
                if not is_cloud_only(p.stat()):   # opening an online-only file downloads it
                    readme = p.read_text(encoding="utf-8", errors="replace")[:1500]
            except OSError:
                pass
            break
    try:
        files = sorted(e.name for e in os.scandir(root))
    except OSError:
        files = []
    return readme, files


def clean(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    return text.splitlines()[0].strip()[:200] if text else ""


def ask_ollama(prompt: str, timeout: float = 120) -> str:
    body = json.dumps({"model": MODEL, "prompt": prompt, "stream": False, "think": False,
                       "options": {"temperature": 0.1, "num_predict": 80}}).encode()
    req = urllib.request.Request(OLLAMA_URL, body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)["response"]


def default_cache_path() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "mothball" / "summaries.json"


class Summarizer:
    def __init__(self, cache_path: Path, ask=ask_ollama):
        self.cache_path = cache_path
        self.ask = ask
        self.available = True
        try:
            self.cache: dict[str, str] = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.cache = {}

    def summarize(self, root: Path, last_active: float, subjects: list[str]) -> str:
        key = f"{root}|{int(last_active)}"   # re-summarize only when the project changed
        if key in self.cache:
            return self.cache[key]
        if not self.available:
            return ""
        readme, files = read_context(root)
        try:
            text = clean(self.ask(build_prompt(root.name, readme, files, subjects)))
        except (OSError, ValueError, KeyError):   # URLError/timeout are OSError; bad JSON is ValueError
            self.available = False                 # Ollama down: stop trying for the rest of this run
            return ""
        self.cache[key] = text
        return text

    def save(self) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(json.dumps(self.cache, indent=1), encoding="utf-8")
