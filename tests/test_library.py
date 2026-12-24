import json
import shutil

import pytest

from src import pipeline
from src.common import DigestError, read_json, write_json
from src.jobs import demo, job_lock
from src.library import build_library
from src.studio import arguments


def test_library_is_explicit_shallow_and_offline(tmp_path, monkeypatch):
    report = demo(tmp_path)
    shutil.copytree(report.parent, tmp_path / "第二讲 #1")
    demo(tmp_path / "nested")
    demo(tmp_path / ".private")
    assert not (tmp_path / "library.html").exists()
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.json").write_text("invalid", encoding="utf-8")
    monkeypatch.setattr("src.summarize.Chat", lambda *a: pytest.fail("unexpected chat"))
    assert pipeline.main(["--library", "."]) == 0
    page = (tmp_path / "library.html").read_text(encoding="utf-8")
    data = json.loads(page.split('id="lessons">')[1].split("</script>")[0])
    assert len(data) == 2
    assert data[0]["path"] == "demo/summary.html"
    assert "%20%231/summary.html" in data[1]["path"]
    assert len(data[0]["rows"]) == 17
    assert str(tmp_path) not in page
    assert not (tmp_path / "batch.json").exists()
    opts = arguments("创建跨课检索页", ".", "云端 AI", "配置默认", "配置默认", "other")
    assert opts == ["--library", "."]
    assert pipeline.main(opts) == 0
    assert (tmp_path / "library.html").read_text(encoding="utf-8") == page


def test_library_avoids_overwrite_and_skips_invalid(tmp_path):
    with pytest.raises(DigestError):
        build_library(tmp_path)
    target = tmp_path / "library.html"
    target.write_text("previous")
    report = demo(tmp_path)
    with pytest.raises(DigestError, match="保留"):
        build_library(tmp_path)
    assert target.read_text() == "previous"
    target.unlink()
    with job_lock(report.parent), pytest.raises(DigestError):
        build_library(tmp_path)
    shutil.copytree(report.parent, tmp_path / "second")
    path = report.parent / "transcript.json"
    payload = read_json(path)
    payload["segments"].pop()
    write_json(path, payload)
    html, skipped = build_library(tmp_path)
    assert html.is_file() and skipped == 1
    assert "demo/summary.html" not in html.read_text(encoding="utf-8")
    assert pipeline.main(["--library", str(tmp_path)]) == 1
    with pytest.raises(SystemExit):
        pipeline.parse_args(["--library", ".", "--output-dir", "a"])
