from pathlib import Path

from src.common import read_json, write_json
from src.render_html import render_html


def test_unsafe_strings_never_become_active(tmp_path, transcript):
    danger = '</template><script>window.bad=1</script><img src=x onerror="alert(1)">'
    data = read_json(transcript)
    data["segments"][0]["text"] = danger
    write_json(transcript, data)
    summary = {
        "meta": {"sub_title": danger, "source_url": 'javascript:alert("x")'},
        "final": {"core_purpose": danger, "key_examples": [danger], "self_check_questions": [danger]},
        "section_notes": [{"section_title": danger, "summary_bullets": [danger]}],
    }
    path = tmp_path / "summary.json"
    write_json(path, summary)
    output = render_html(path, transcript, tmp_path / "out.html")
    html = output.read_text(encoding="utf-8")
    assert danger not in html and "javascript:alert" not in html
    assert "&lt;script&gt;" in html and html.count("<script>") == 1
    assert "<img" not in output.with_suffix(".md").read_text(encoding="utf-8")
    assert "Content-Security-Policy" in html


def test_source_link_canonical_and_no_personal_paths(tmp_path, transcript):
    meta = {"source_url": "https://icourse.fudan.edu.cn/livingroom?course_id=C1&sub_id=S2&secret=X"}
    write_json(tmp_path / "summary.json", {"meta": meta, "final": {}})
    report = render_html(tmp_path / "summary.json", transcript, tmp_path / "out.html")
    text = report.read_text(encoding="utf-8")
    assert "course_id=C1&amp;sub_id=S2" in text and "secret=X" not in text
    assert str(Path.cwd()) not in text
