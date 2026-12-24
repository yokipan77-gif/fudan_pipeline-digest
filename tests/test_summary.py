import io
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError

import pytest

from src import llm, summarize
from src.common import DigestError, read_json, write_json
from src.config import Config
from src.transcript import load_transcript


def _fake_answers(monkeypatch):
    calls = []

    def reply(self, system, content):
        calls.append((system, content))
        if system.startswith(llm.MAP_PROMPT):
            row = json.loads(content)[0]
            return json.dumps({"section_title": "段落", "points": [{"text": row["text"], "id": 1}]})
        if system.startswith(llm.MERGE_PROMPT):
            return '{"digest":"合并的小节"}'
        return json.dumps(
            {
                "core_purpose": "理解加权平均",
                "overall_summary": "比较时注意权重",
                "self_check_questions": [
                    {"question": "什么是总通过率？", "answer": "各层通过率的加权平均"}
                ],
            }
        )

    monkeypatch.setattr(llm.Chat, "_request", reply)
    return calls


def test_chunk_bounds_long_line_and_escape():
    line = ('\\"内容' * 800) + "长句结尾"
    chunks = summarize._make_chunks([{"start": 0, "end": 60, "text": line}], max_chars=256)
    assert len(chunks) > 2
    assert all(len(c.text) <= 256 for c in chunks)
    assert "".join(row["text"] for c in chunks for row in c.rows) == line


def test_chunks_window_and_overlap():
    chunks = summarize._make_chunks(
        [
            {"start": 4, "end": 55, "text": "A"},
            {"start": 6, "end": 8, "text": "B"},
            {"start": 484, "end": 497, "text": "C"},
        ]
    )
    assert [(c.start, c.end) for c in chunks] == [(4, 55), (484, 497)]


def test_remap_only_edited_section(transcript, monkeypatch):
    cfg = Config({"mode": "local"})
    calls = _fake_answers(monkeypatch)
    do = summarize.summarize_transcript
    result = do(transcript, cfg=cfg, meta={"lecturer_name": "DO_NOT_SEND", "source_url": "secret"})
    assert len(calls) == 4
    assert "DO_NOT_SEND" not in str(calls) and "secret" not in str(calls)
    assert result["final"]["self_check_questions"][0]["start"] == 30
    assert result["final"]["self_check_questions"][0]["kind"] == "excerpt"
    assert [c["start"] for c in result["final"]["chapter_outline"]] == [0, 490, 980]
    calls.clear()
    assert do(transcript, cfg=cfg, meta={"sub_title": "改标题"})["meta"]["sub_title"] == "改标题"
    assert not calls
    data = read_json(transcript)
    data["segments"][1]["text"] = "只修改第一小节。"
    write_json(transcript, data)
    do(transcript, cfg=cfg)
    assert len(calls) == 2
    assert "只修改" in calls[0][1]
    calls.clear()
    data["segments"][1]["start"] = 32
    write_json(transcript, data)
    do(transcript, cfg=cfg)
    assert len(calls) == 2
    calls.clear()
    do(transcript, cfg=cfg.override(local_model="new-model"))
    assert len(calls) == 4
    calls.clear()
    do(transcript, cfg=cfg.override(local_model="new-model"), force=True)
    assert len(calls) == 4


def test_invalid_model_response_never_committed(transcript, monkeypatch):
    cfg = Config({"mode": "local", "api_attempts": 1})
    calls = _fake_answers(monkeypatch)
    real = llm.Chat._request

    def intermittent(self, system, content):
        if "第二部分" in content:
            return '{"points":[]}'
        return real(self, system, content)

    monkeypatch.setattr(llm.Chat, "_request", intermittent)
    with pytest.raises(DigestError, match="JSON"):
        summarize.summarize_transcript(transcript, cfg=cfg)
    assert not (transcript.parent / "summary.json").is_file()
    notes = read_json(transcript.parent / "section_notes.json")
    assert notes and all(note["_chunk_start"] != 490 for note in notes)
    monkeypatch.setattr(llm.Chat, "_request", real)
    calls.clear()
    result = summarize.summarize_transcript(transcript, cfg=cfg)
    assert len(calls) == 4 - len(notes)
    assert [n["_chunk_start"] for n in result["section_notes"]] == [0, 490, 980]


def test_corrupt_checkpoint_and_v1_ignored(transcript, monkeypatch):
    calls = _fake_answers(monkeypatch)
    path = transcript.parent / "section_notes.json"
    write_json(path, [{"_raw": "oops", "_error": "bad"}] * 10)
    cfg = Config({"mode": "local"})
    summarize.summarize_transcript(transcript, cfg=cfg)
    assert len(calls) == 4
    data = read_json(path)
    data[1]["summary_bullets"] = ["not from the source"]
    write_json(path, data)
    (transcript.parent / "summary.json").write_text("broken")
    calls.clear()
    restored = summarize.summarize_transcript(transcript, cfg=cfg)
    assert not calls and "not from the source" not in str(restored)
    backup = transcript.parent / ".checkpoints"
    (backup / "summaries" / (restored["_key"] + ".json")).write_text("broken")
    (backup / "notes" / (data[1]["_key"] + ".json")).write_text("broken")
    write_json(path, data)
    (transcript.parent / "summary.json").write_text("broken")
    summarize.summarize_transcript(transcript, cfg=cfg)
    assert len(calls) == 2
    assert "not from the source" not in str(calls)


def test_mode_switch_preserves_model_work(transcript, monkeypatch):
    calls = _fake_answers(monkeypatch)
    cfg = Config({"mode": "local"})
    result = summarize.summarize_transcript(transcript, cfg=cfg)
    assert len(calls) == 4
    calls.clear()
    summarize.summarize_transcript(transcript, cfg=Config())
    restored = summarize.summarize_transcript(transcript, cfg=cfg)
    assert not calls and restored == result
    assert read_json(transcript.parent / "section_notes.json") == result["section_notes"]


def test_parallel_maps_preserve_order(transcript, monkeypatch):
    _fake_answers(monkeypatch)
    cfg = Config({"mode": "local", "summary_workers": 3})
    output = summarize.summarize_transcript(transcript, cfg=cfg)
    assert [n["_chunk_start"] for n in output["section_notes"]] == [0, 490, 980]


def test_recursive_reduce_reuses_checkpoints(monkeypatch, tmp_path):
    calls = _fake_answers(monkeypatch)
    cfg = Config({"mode": "local", "reduce_chars": 2048})
    notes = [
        {"section_title": str(i), "concepts": [], "examples": [], "summary_bullets": ["x" * 500]}
        for i in range(15)
    ]
    chat = llm.Chat(cfg)
    summarize._reduce(notes, cfg, chat, tmp_path, False)
    assert len(calls) > 2 and all(len(content) <= 2048 for _, content in calls)
    calls.clear()
    summarize._reduce(notes, cfg, chat, tmp_path, False)
    assert len(calls) == 1


def test_reduce_does_not_loop():
    with pytest.raises(DigestError, match="reduce_chars"):
        summarize._groups(["x" * 5000], 2048)


def test_extract_and_reference_correction(transcript):
    chunks = summarize._make_chunks(load_transcript(transcript)["segments"])
    chunk = chunks[0]
    note = llm.validate_map(
        {
            "section_title": "测试",
            "points": [
                {"text": "总通过率是各层通过率的加权平均。", "id": 1},
                {"text": "把各层的比率加权平均。", "id": 1},
            ],
        },
        len(chunk.rows),
    )
    summarize._align_sources(note, chunk)
    assert note["source_ids"] == [2, 2]
    assert note["source_methods"] == ["literal", "suggested"]
    extract = summarize.extract(chunk)
    assert all(point in [row["text"] for row in chunk.rows] for point in extract["summary_bullets"])


def test_false_answers_fall_back_to_verbatim_cloze():
    cards = summarize._study_cards(
        [
            {"question": "下午6点关闭。", "answer": "正确"},
            {"question": "下午6点关闭吗？", "answer": "下午5点"},
        ],
        [{"source_starts": [0.4], "concepts": []}],
        [{"start": 0.4, "text": "开放时间是早上9点至下午5点。"}],
    )
    assert len(cards) == 1 and cards[0]["kind"] == "cloze"
    assert "6" not in str(cards)
    assert cards[0]["question"].split("　")[1].replace("____", cards[0]["answer"]) == cards[0]["quote"]


def test_429_503_invalid_json_then_success(monkeypatch):
    monkeypatch.setattr(llm.time, "sleep", lambda _: None)
    replies = iter(
        [
            429,
            503,
            "xx",
            "   ",
            '{"section_title":"标题","points":[{"text":"内容","id":5}]}',
            'Here is JSON: {"section_title":"标题","points":[{"text":"内容","id":1}]}',
        ]
    )
    client = llm.Chat(Config({"mode": "local", "api_attempts": 6}))

    def answer(*args):
        value = next(replies)
        if isinstance(value, int):
            raise HTTPError("https://redacted", value, "error", {}, io.BytesIO())
        return value

    monkeypatch.setattr(client, "_request", answer)
    assert client.generate("system", "message", lambda d: llm.validate_map(d, 1))["source_ids"] == [1]


@pytest.mark.parametrize("raw", [None, "", "not-json", '{"points":[]}', '{"a":5}', "[]"])
def test_malformed_never_becomes_a_note(raw, monkeypatch):
    client = llm.Chat(Config({"mode": "local", "api_attempts": 1}))
    monkeypatch.setattr(client, "_request", lambda *args: raw)
    with pytest.raises(DigestError):
        client.generate("system", "message", llm.validate_reduce)


def test_invalid_auth_never_logs_key(monkeypatch, capsys):
    client = llm.Chat(Config({"mode": "local"}))

    def reject(*args):
        raise HTTPError("https://example.test/?PRIVATE", 401, "SECRET", {}, io.BytesIO())

    monkeypatch.setattr(client, "_request", reject)
    with pytest.raises(DigestError) as exc:
        client.generate("system", "message", llm.validate_reduce)
    text = str(exc.value) + capsys.readouterr().out
    assert "401" in text and "SECRET" not in text and "PRIVATE" not in text


def test_real_loopback_no_cloud_key_or_redirect(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "never-pass-this")
    monkeypatch.delenv("DIGEST_LOCAL_API_KEY", raising=False)
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, self.headers.get("Authorization"), body))
            if self.path.startswith("/redirect"):
                self.send_response(307)
                self.send_header("Location", "/forbidden")
                self.end_headers()
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(
                json.dumps(
                    {
                        "choices": [{"message": {"content": '{"digest":"ok"}'}}],
                        "usage": {"total_tokens": 42},
                    }
                ).encode()
            )

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            cfg = Config({"mode": "local", "local_base_url": base + "/v1"})
            client = llm.Chat(cfg)
            assert client.generate("json", "test", llm.validate_merge) == {"digest": "ok"}
            assert client.tokens == 42
            redirect = llm.Chat(cfg.override(local_base_url=base + "/redirect"))
            with pytest.raises(DigestError, match="307"):
                redirect.generate("json", "test", llm.validate_merge)
            assert [path for path, _, _ in requests] == [
                "/v1/chat/completions",
                "/redirect/chat/completions",
            ]
            assert all(auth is None for _, auth, _ in requests)
            assert "never-pass-this" not in str(requests)
        finally:
            server.shutdown()
            worker.join()
