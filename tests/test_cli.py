import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from src import pipeline
from src.common import DigestError, cached, read_json, slug, write_json
from src.config import DEFAULTS, Config, load_config
from src.jobs import Options, Runner, Source, demo, job_lock
from src.studio import arguments
from src.transcript import load_transcript


def test_example_matches_defaults(sample):
    assert read_json(sample.parents[1] / "config.example.json") == DEFAULTS


def test_no_dependencies_or_config_for_demo(sample, tmp_path):
    result = subprocess.run(
        [sys.executable, "-S", "-m", "src.pipeline", "--demo", "--output-dir", str(tmp_path)],
        capture_output=True,
        cwd=sample.parents[1],
        check=True,
    )
    assert result.returncode == 0
    assert (tmp_path / "demo/summary.html").is_file()
    assert (tmp_path / "demo/summary.md").read_text(encoding="utf-8").startswith("# 辛普森悖论")
    assert not (tmp_path / "cookies").exists()


def test_demo_cannot_trample_real_notes(tmp_path):
    write_json(tmp_path / "demo/summary.json", {"meta": {"sub_title": "real"}})
    with pytest.raises(DigestError):
        demo(tmp_path)
    assert read_json(tmp_path / "demo/summary.json")["meta"]["sub_title"] == "real"


def test_config_paths_secrets_and_no_side_effects(tmp_path, monkeypatch):
    path = tmp_path / "private" / "settings.json"
    write_json(path, {"deepseek_api_key": "stored", "output_dir": "out", "mode": "ai"})
    cfg = load_config(path)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "new")
    monkeypatch.delenv("DIGEST_API_KEY", raising=False)
    monkeypatch.delenv("DIGEST_LOCAL_API_KEY", raising=False)
    assert cfg.output_dir == (path.parent / "out").resolve()
    assert cfg.api_key == "new"
    assert cfg.override(mode="local").api_key == ""
    with pytest.raises(DigestError, match="DIGEST_API_KEY"):
        _ = cfg.override(deepseek_base_url="https://api.example.test").api_key
    assert not cfg.output_dir.exists()
    assert not cfg.cache_dir.exists()


@pytest.mark.parametrize(
    "value",
    [
        "http://example.org",
        "https://127.0.0.1.example",
        "http://u@localhost",
        "http://127.0.0.1:65536",
        "http://[bad",
        "file:///secrets",
        "http://127.0.0.1/x?token=abc",
        "http://localhost\\@example.test/",
    ],
)
def test_local_endpoint_boundaries(value):
    with pytest.raises(DigestError):
        _ = Config({"mode": "local", "local_base_url": value}).endpoint


@pytest.mark.parametrize("value", [0, -4, 129, 0.4, "4", True])
def test_config_positive_int(value):
    with pytest.raises(DigestError, match="whisper_batch_size"):
        Config({"whisper_batch_size": value})


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["--demo", "url"],
        ["--course-id", "23"],
        ["--list"],
        ["--limit", "0", "--folder", "."],
        ["--course-id", "123", "--sub-id", "23", "--all"],
        ["--input", "f.mp4", "--url", "https://x.test"],
        ["--resume", "out", "--force-from", "download"],
        ["--render", "out", "--output-dir", "out"],
    ],
)
def test_bad_combinations(argv):
    with pytest.raises(SystemExit) as exc:
        pipeline.parse_args(argv)
    assert exc.value.code == 2


def test_bad_json_configuration(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    Path("config.json").write_text('{"token":"FAKE_SECRET",}', encoding="utf-8")
    assert pipeline.main(["--input", "a.mp4"]) == 1
    assert "FAKE_SECRET" not in capsys.readouterr().err
    assert pipeline.main(["--demo"]) == 0


def test_relative_settings_cli_absolute_output(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    config = tmp_path / "cfg/file.json"
    write_json(config, {"whisper_device": "cuda", "output_dir": "cache"})
    args = pipeline.parse_args(
        ["--config", str(config), "--input", "a.mp4", "--device", "cpu", "--output-dir", "out"]
    )
    cfg = pipeline.configured(args)
    assert cfg.output_dir == tmp_path / "out"
    assert cfg["whisper_device"] == "cpu"


def test_slug_windows_and_traversal():
    for value in ("..", "../x", "\\..\\x", ". ", " .. ", "C:\\q::test", "CON", "lpt1.txt", "／"):
        safe = slug(value)
        assert safe not in ("", ".", "..", "CON", "lpt1.txt")
        assert not set('\\/:*?"<>|') & set(safe)


def test_lock_released_after_error(tmp_path):
    with job_lock(tmp_path), pytest.raises(DigestError), job_lock(tmp_path):
        pass
    with job_lock(tmp_path):
        pass


def test_batch_failure_record_then_repair(tmp_path):
    inputs = tmp_path / "lessons"
    inputs.mkdir()
    good = "1\n00:00:00,120 --> 00:00:02,508\n今天有 30 人来上课。\n"
    (inputs / "same.srt").write_text(good, encoding="utf-8")
    (inputs / "same.vtt").write_text("invalid", encoding="utf-8")
    (inputs / "config.json").write_text('{"token":"FAKE_SECRET"}', encoding="utf-8")
    args = ["--folder", str(inputs), "--output-dir", str(tmp_path / "out")]
    assert pipeline.main(args) == 1
    [summary] = (tmp_path / "out").glob("*/batch.json")
    data = read_json(summary)
    assert data["completed"] == data["failed"] == 1
    index = summary.with_name("index.html")
    assert "FAKE_SECRET" not in index.read_text(encoding="utf-8")
    (inputs / "same.vtt").write_text("WEBVTT\n\n" + good.replace(",", "."), encoding="utf-8")
    assert pipeline.main(args) == 0
    assert read_json(summary)["completed"] == 2
    assert len(list(summary.parent.glob("*/summary.html"))) == 2
    assert all((summary.parent / item["report"]).is_file() for item in read_json(summary)["items"])


def test_input_and_resume_do_not_need_browser_or_api(tmp_path, transcript, monkeypatch):
    monkeypatch.setattr("src.icourse_api.connect", lambda cfg: pytest.fail("unexpected browser"))
    monkeypatch.setattr("src.summarize.Chat", lambda cfg: pytest.fail("unexpected LLM"))
    source = Source.local(transcript)
    out = source.directory(tmp_path)
    assert pipeline.main(["--input", str(transcript), "--output-dir", str(tmp_path)]) == 0
    data = load_transcript(out / "transcript.json")
    data["segments"][0]["text"] = "这是我修正的句子。"
    write_json(out / "transcript.json", data)
    assert pipeline.main(["--render", str(out)]) == 1
    assert pipeline.main(["--resume", str(out)]) == 0
    assert "这是我修正的句子" in (out / "summary.html").read_text(encoding="utf-8")
    assert pipeline.main(["--render", str(out)]) == 0


def test_v1_migration_never_writes_source(tmp_path, sample):
    original = tmp_path / "old"
    shutil.copytree(sample, original)
    write_json(
        original / "summary.json",
        {
            "meta": {"sub_title": "旧笔记"},
            "final": {
                "chapter_outline": [{"ts": "01:00", "title": "大纲"}],
                "key_concepts": ["概念"],
                "self_check_questions": ["问题？"],
                "notes_to_lecturer": ["补充说明"],
            },
            "section_notes": [
                {"section_title": "分段一", "summary_bullets": ["要点一"], "_chunk_start": 0}
            ],
        },
    )
    before = {p.name: p.read_bytes() for p in original.iterdir() if p.is_file()}
    argv = ["--migrate", str(original), "--output-dir", str(tmp_path)]
    assert pipeline.main(argv) == 0
    [report] = tmp_path.glob("migrated/*/summary.html")
    for text in ["旧笔记", "概念", "问题？", "要点一", "补充说明", "大纲"]:
        assert text in report.read_text(encoding="utf-8")
    assert pipeline.main(argv) == 1
    assert before == {p.name: p.read_bytes() for p in original.iterdir() if p.is_file()}


def test_no_stale_summary_in_skip_mode(tmp_path, transcript):
    src = Source.local(transcript)
    cfg = Config()
    Runner(cfg, Options()).run(src, tmp_path)
    tr = read_json(transcript)
    tr["segments"].pop()
    write_json(transcript, tr)
    with pytest.raises(DigestError, match="不匹配"):
        Runner(cfg, Options(skip_summary=True)).run(src, tmp_path)


def test_studio_preserves_path_and_mode():
    args = arguments("本地文件 / 字幕", '"a b.mp4"', "本机大模型", "cpu", "small", "out")
    opts = pipeline.parse_args(args)
    assert (str(opts.input), opts.mode, opts.model, opts.device) == ("a b.mp4", "local", "small", "cpu")
    assert "--all" in arguments("icourse 整门课 ID", "123", "仅转写（本机）", "配置默认", "配置默认", "")
    with pytest.raises(DigestError):
        arguments("HTTPS 媒体直链", "--demo", "仅转写（本机）", "配置默认", "配置默认", "")


def test_cache_tolerates_bad_checkpoint(tmp_path):
    path = tmp_path / "test.json"
    path.write_text("bad")
    assert cached(path) == {}
    write_json(path, ["wrong type"])
    assert cached(path) == {}
    assert json.loads(path.read_text()) == ["wrong type"]
