import urllib.error

from mothball.summarize import Summarizer, build_prompt, clean


def test_clean_strips_think_block_and_extra_lines():
    assert clean("<think>\nhmm\n</think>\n\nA Tauri desktop app.\nMore text") == "A Tauri desktop app."


def test_prompt_has_context_and_no_advice_rule():
    p = build_prompt("bot", "# Bot\nA chat bot", ["package.json"], ["fix login"])
    assert "fix login" in p and "package.json" in p and "no advice" in p


def test_summary_is_cached_across_runs(tmp_path):
    calls = []
    s = Summarizer(tmp_path / "c.json", ask=lambda prompt: calls.append(prompt) or "A thing.")
    (tmp_path / "proj").mkdir()
    assert s.summarize(tmp_path / "proj", 100.0, []) == "A thing."
    assert s.summarize(tmp_path / "proj", 100.0, []) == "A thing."
    assert len(calls) == 1
    s.save()
    s2 = Summarizer(tmp_path / "c.json", ask=lambda prompt: "other")
    assert s2.summarize(tmp_path / "proj", 100.0, []) == "A thing."


def test_ollama_down_disables_llm_for_the_run(tmp_path):
    calls = []

    def down(prompt):
        calls.append(1)
        raise urllib.error.URLError("connection refused")

    s = Summarizer(tmp_path / "c.json", ask=down)
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    assert s.summarize(tmp_path / "a", 1.0, []) == ""
    assert s.summarize(tmp_path / "b", 1.0, []) == ""
    assert len(calls) == 1 and s.available is False
