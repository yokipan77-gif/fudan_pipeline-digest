import io
from types import SimpleNamespace

import pytest

from src import download, transcribe
from src.common import DigestError, cached, write_json
from src.config import Config
from src.jobs import Options, Runner, Source
from src.transcript import export_transcript


def test_windows_gpu_libraries_and_device_policy(monkeypatch):
    monkeypatch.setattr(transcribe, "missing_cuda_libraries", lambda: ["cublas64_12"])
    assert transcribe.select_device("auto", 1) == "cpu"
    assert transcribe.select_device("cpu", 1) == "cpu"
    with pytest.raises(DigestError, match="cublas"):
        transcribe.select_device("cuda", 1)
    monkeypatch.setattr(transcribe, "missing_cuda_libraries", lambda: [])
    assert transcribe.select_device("auto", 1) == "cuda"
    assert transcribe.select_device("auto", 0) == "cpu"
    with pytest.raises(DigestError, match="CUDA"):
        transcribe.select_device("cuda", 0)


def test_hotwords_alignment_and_cache_keys():
    pytest.importorskip("numpy")
    cfg = Config({"whisper_device": "cpu", "whisper_hotwords": "辛普森悖论", "word_timestamps": True})
    assert transcribe.asr_settings(cfg) != transcribe.asr_settings(cfg.override(word_timestamps=False))
    assert transcribe.asr_settings(cfg) != transcribe.asr_settings(cfg.override(whisper_hotwords=""))
    engine = transcribe.Engine(cfg)

    def decode(*args, **kw):
        assert kw["hotwords"] == "辛普森悖论"
        assert kw["word_timestamps"] and not kw["without_timestamps"]
        return [], SimpleNamespace(language="zh")

    engine.pipeline = SimpleNamespace(transcribe=decode)
    engine.recognize(b"\x01\x03" * transcribe.RATE, "zh")
    with pytest.raises(DigestError, match="400"):
        Config({"whisper_hotwords": "x" * 401})


def test_exact_end_does_not_leave_microblock():
    pytest.importorskip("numpy")
    block = b"\x02\x00" * 30 * transcribe.RATE
    assert list(transcribe.split_pcm(io.BytesIO(block), 30)) == [(0, block)]


@pytest.mark.parametrize(
    "url",
    [
        "http://media.example.test/a",
        "file:///private",
        "https://user:password@example.test",
        "https://a.test/\nheader",
        "https://a.test\\@b.test",
        "https://[invalid",
        "not a url",
    ],
)
def test_reject_dangerous_media(url):
    with pytest.raises(DigestError):
        Source.direct(url)


@pytest.mark.parametrize(
    "chunks,size",
    [([], 0), ([b"<html>denied"], 0), ([b'{"error":"msg"}'], 0), ([b"123"], 4), ([b"#EXTM3U\n"], 0)],
)
def test_partial_media_never_published(tmp_path, chunks, size):
    old = tmp_path / "kept.mp4"
    old.write_bytes(b"good media")
    with pytest.raises(DigestError):
        download.write_media(old, chunks, size)
    assert old.read_bytes() == b"good media"
    assert list(tmp_path.iterdir()) == [old]


def test_download_does_not_emit_url(tmp_path, monkeypatch, capsys):
    class Offline:
        def open(self, request, timeout):
            raise OSError(request.full_url)

    monkeypatch.setattr(download, "build_opener", lambda *args: Offline())
    with pytest.raises(DigestError) as err:
        download.download_https("https://example.test/video?token=DO_NOT_PRINT", tmp_path / "dest")
    assert "DO_NOT_PRINT" not in str(err.value) + capsys.readouterr().out


def test_local_file_and_audio_fingerprints(tmp_path, monkeypatch):
    path = tmp_path / "video.mp4"
    path.write_bytes(b"source")
    root = tmp_path / "out"
    cfg = Config()
    source = Source.local(path)
    calls = []

    def extract(original, target, cfg):
        calls.append("extract")
        target.write_bytes(original.read_bytes())

    def transcribe_file(audio, cfg, output_dir, engine, force):
        calls.append("ASR")
        result = {"segments": [{"i": 0, "start": 0, "end": 2, "text": "text"}], "duration": 2}
        export_transcript(result, output_dir)
        return result

    monkeypatch.setattr(download, "ffmpeg", lambda cfg: "ffmpeg")
    monkeypatch.setattr(download, "extract_audio", extract)
    monkeypatch.setattr(transcribe, "transcribe_audio", transcribe_file)
    runner = Runner(cfg, Options())
    report = runner.run(source, root)
    runner.run(source, root)
    assert calls == ["extract", "ASR"]
    report.with_name("audio.opus").write_bytes(b"broken")
    runner.run(source, root)
    assert calls == ["extract", "ASR", "extract", "ASR"]
    path.write_bytes(b"edited")
    runner.run(source, root)
    assert calls[-2:] == ["extract", "ASR"] and len(calls) == 6
    Runner(cfg.override(whisper_language="en"), Options()).run(source, root)
    assert calls.count("ASR") == 4
    assert path.read_bytes() == b"edited"


def test_model_legacy_cache_and_explicit_path(tmp_path):
    model = tmp_path / "whisper-models" / "Systran--faster-whisper-large-v3"
    model.mkdir(parents=True)
    cfg = Config({"cache_dir": str(tmp_path)})
    assert transcribe.resolve_model(cfg) == "large-v3"
    for filename in ("config.json", "model.bin", "tokenizer.json"):
        (model / filename).touch()
    assert transcribe.resolve_model(cfg) == str(model)
    assert transcribe.resolve_model(cfg.override(whisper_model=str(model))) == str(model)
    with pytest.raises(DigestError):
        transcribe.resolve_model(cfg.override(whisper_model=str(tmp_path / "missing")))


def test_no_audio_output_on_ffmpeg_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(download, "ffmpeg", lambda cfg: "ffmpeg")
    monkeypatch.setattr(download.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=1))
    target = tmp_path / "test.wav"
    with pytest.raises(DigestError):
        download.extract_audio(tmp_path / "test.mp4", target, Config())
    assert not target.is_file()


def test_asr_block_gapless():
    np = pytest.importorskip("numpy")
    wave = np.random.default_rng(1).integers(-2000, 2000, size=transcribe.RATE * 73, dtype="int16")
    wave[-150:] = 0
    blocks = list(transcribe.split_pcm(io.BytesIO(wave.tobytes()), 30))
    assert len(blocks) == 3
    assert b"".join(block[1] for block in blocks) == wave.tobytes()
    for i, (offset, data) in enumerate(blocks):
        assert len(data) <= 30 * 2 * transcribe.RATE
        assert 2 * offset == sum(len(block[1]) for block in blocks[:i])


def test_asr_resume_does_not_repeat_finished_blocks(tmp_path, monkeypatch):
    pytest.importorskip("numpy")
    samples = transcribe.RATE * 30
    data = b"a\0" * samples + b"b\0" * samples
    monkeypatch.setattr(transcribe, "pcm_stream", lambda *a: io.BytesIO(data))
    cfg = Config({"whisper_block_seconds": 30})
    calls = []

    def recognize(pcm, language):
        calls.append(hash(pcm))
        if len(calls) == 2:
            raise DigestError("interrupt")
        return {
            "segments": [{"start": 0, "end": 1, "text": "文字"}],
            "language": "zh",
            "device": "cpu",
            "compute_type": "int8",
            "batch_size": 1,
        }

    engine = SimpleNamespace(recognize=recognize)
    path = tmp_path / "audio.opus"
    with pytest.raises(DigestError, match="interrupt"):
        transcribe.transcribe_audio(path, cfg=cfg, engine=engine)
    assert not (tmp_path / "transcript.json").exists()
    first = cached(tmp_path / ".checkpoints/asr/00000.json")
    assert first["data"]["segments"][0]["text"] == "文字"
    result = transcribe.transcribe_audio(path, cfg=cfg, engine=engine)
    assert calls.count(calls[0]) == 1  # first block was never repeated
    assert calls[1] == calls[2]  # failed block retried with identical bytes
    assert len(calls) == len(result["segments"]) + 1
    assert result["segments"][1]["start"] > 20
    assert result["duration"] == 60
    before = len(calls)
    transcribe.transcribe_audio(path, cfg=cfg, engine=engine)
    assert len(calls) == before
    write_json(tmp_path / ".checkpoints/asr/00000.json", {"key": "bad"})
    transcribe.transcribe_audio(path, cfg=cfg, engine=engine)
    assert len(calls) == before + 1


def test_oom_retries_same_block_and_device():
    pytest.importorskip("numpy")
    engine = transcribe.Engine(Config({"whisper_device": "cuda", "whisper_batch_size": 8}))
    batches = []

    def recognize(*a, **kw):
        batches.append(kw["batch_size"])
        if kw["batch_size"] > 2:
            raise RuntimeError("CUDA out of memory")
        return [SimpleNamespace(start=0, end=0.5, text="hey")], SimpleNamespace(language="en")

    engine.pipeline = SimpleNamespace(transcribe=recognize)
    result = engine.recognize(b"\x01\x03" * transcribe.RATE, "en")
    assert result["device"] == "cuda" and batches == [8, 4, 2]


def test_empty_asr_rejected(tmp_path, monkeypatch):
    pytest.importorskip("numpy")
    monkeypatch.setattr(transcribe, "pcm_stream", lambda *a: io.BytesIO(b"\x00\x00" * 16000))
    engine = SimpleNamespace(
        recognize=lambda *a: {"segments": [], "device": "cpu", "compute_type": "int8"}
    )
    with pytest.raises(DigestError, match="没有有效语音"):
        transcribe.transcribe_audio(tmp_path / "nothing", cfg=Config(), engine=engine)
    assert not (tmp_path / "transcript.json").exists()
