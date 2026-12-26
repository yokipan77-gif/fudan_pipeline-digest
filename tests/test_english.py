"""Bilingual study notes keep the transcript and its language independent."""

import json

import pytest

from src import llm, pipeline, summarize
from src.common import DigestError, read_json
from src.config import Config
from src.jobs import Source


def test_language_flags_are_independent():
    speech = pipeline.configured(pipeline.parse_args(["--input", "talk.mp4", "--language", "en"]))
    assert (speech["whisper_language"], speech["output_language"]) == ("en", "zh")
    notes = pipeline.configured(pipeline.parse_args(["--input", "talk.mp4", "--output-language", "en"]))
    assert (notes["whisper_language"], notes["output_language"]) == ("zh", "en")
    with pytest.raises(DigestError, match="output_language"):
        Config({"output_language": "auto"})
    for action in ("--render", "--migrate"):
        with pytest.raises(SystemExit):
            pipeline.parse_args([action, "saved", "--output-language", "en"])


def test_demo_does_not_overwrite_personal_work(tmp_path):
    directory = tmp_path / "demo-en"
    directory.mkdir()
    notes = directory / "summary.md"
    notes.write_text("personal notes", encoding="utf-8")
    assert pipeline.main(["--demo", "--output-language", "en", "--output-dir", str(tmp_path)]) != 0
    assert notes.read_text(encoding="utf-8") == "personal notes"


def test_english_demo_and_library(tmp_path, monkeypatch):
    monkeypatch.setattr(summarize, "Chat", lambda cfg: pytest.fail("unexpected model"))
    assert pipeline.main(["--demo", "--output-language", "en", "--output-dir", str(tmp_path)]) == 0
    [page] = tmp_path.glob("*/summary.html")
    assert '<html lang="en">' in page.read_text(encoding="utf-8")
    md = page.with_suffix(".md").read_text(encoding="utf-8")
    assert "## Quiz" in md and "Fill in the blank" in md and "08:32" in md
    assert pipeline.main(["--library", str(tmp_path), "--output-language", "en"]) == 0
    library = (tmp_path / "library.html").read_text(encoding="utf-8")
    assert "Search your lectures" in library and "1 lecture · 17 passages" in library


@pytest.mark.parametrize("mode", ["extractive", "transcript"])
def test_resume_changes_labels_only(tmp_path, mode):
    source = tmp_path / "talk.srt"
    line = "关键概念与自测。这里有 20 道题。"
    source.write_text(f"1\n00:00:00,000 --> 00:00:03,000\n{line}\n", encoding="utf-8")
    root = Source.local(source).directory(tmp_path)
    assert pipeline.main(["--input", str(source), "--mode", mode, "--output-dir", str(tmp_path)]) == 0
    original = (root / "transcript.json").read_bytes()
    assert pipeline.main(["--resume", str(root), "--mode", mode, "--output-language", "en"]) == 0
    assert (root / "transcript.json").read_bytes() == original
    assert read_json(root / "summary.json")["output_language"] == "en"
    assert pipeline.main(["--render", str(root)]) == 0
    md = (root / "summary.md").read_text(encoding="utf-8")
    assert "Imported captions" in md and line in md


@pytest.mark.parametrize("mode", ["local", "ai"])
def test_model_prompts_and_checkpoints_are_language_specific(monkeypatch, transcript, mode):
    calls = []

    def reply(self, system, content):
        calls.append(system)
        if system == llm.EN_MAP and calls.count(llm.EN_MAP) == 1:
            return "{}"  # Exercise the correction prompt.
        if system.startswith((llm.MAP_PROMPT, llm.EN_MAP)):
            # Identical long section text forces merging under both languages.
            point = {"id": 1, "text": json.loads(content)[0]["text"]}
            return json.dumps({"section_title": "A", "points": [point], "examples": ["x" * 800]})
        if system in (llm.MERGE_PROMPT, llm.EN_MERGE):
            return '{"digest":"A"}'
        return json.dumps(
            {
                "core_purpose": "A",
                "overall_summary": "Weights" if system == llm.EN_REDUCE else "权重",
                "self_check_questions": [],
            }
        )

    monkeypatch.setenv("DEEPSEEK_API_KEY", "fake")
    monkeypatch.setattr(llm.Chat, "_request", reply)
    monkeypatch.setattr(llm.time, "sleep", lambda _: None)
    zh = Config({"mode": mode, "reduce_chars": 2048})
    en = zh.override(output_language="en")
    run = summarize.summarize_transcript
    chinese = run(transcript, cfg=zh)
    calls.clear()
    english = run(transcript, cfg=en)
    assert set(llm.PROMPTS["en"]) <= set(calls)
    assert calls[1].startswith(llm.EN_MAP) and calls[1].removeprefix(llm.EN_MAP).isascii()
    assert english["final"]["overall_summary"] == "Weights"
    assert english["_key"] != chinese["_key"]
    calls.clear()
    assert run(transcript, cfg=zh) == chinese
    assert run(transcript, cfg=en) == english
    assert not calls
