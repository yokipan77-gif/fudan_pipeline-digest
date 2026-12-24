"""Bounded-memory faster-whisper ASR with resumable, silence-aligned blocks."""

from __future__ import annotations

import hashlib
import os
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

from .common import DigestError, cached, fingerprint, log, timestamp, write_json
from .config import Config, load_config
from .download import pcm_stream
from .transcript import export_transcript, normalize

RATE = 16000


def prepare_cuda() -> None:
    """Make CUDA wheel DLLs visible in both venv and standard Windows layouts."""
    if sys.platform != "win32":
        return
    paths = []
    for root in sys.path:
        if not root or not Path(root).is_absolute() or Path(root).name != "site-packages":
            continue
        for lib in ("cublas", "cudnn", "cuda_runtime"):
            folder = Path(root) / "nvidia" / lib / "bin"
            if folder.is_dir() and str(folder) not in os.get_exec_path():
                paths.append(str(folder))
    if paths:
        os.environ["PATH"] = os.pathsep.join([*paths, os.environ.get("PATH", "")])


def missing_cuda_libraries() -> list[str]:
    """Win32 CUDA libraries have to be discoverable before the first CT2 inference."""
    if sys.platform != "win32":
        return []
    from ctypes.util import find_library

    prepare_cuda()
    return [lib for lib in ("cublas64_12", "cudnn64_9") if not find_library(lib)]


def select_device(requested: str, count: int) -> str:
    if requested == "cpu":
        return "cpu"
    if not count:
        if requested == "cuda":
            raise DigestError("未检测到 CUDA 设备，请检查驱动或使用 --device cpu。")
        return "cpu"
    missing = missing_cuda_libraries()
    if missing:
        notice = "找不到 " + "、".join(missing) + '，请安装 ".[cuda]" 并重新启动。'
        if requested == "cuda":
            raise DigestError(notice)
        log(f"[转写] {notice} 本次 auto 使用 CPU。")
        return "cpu"
    return "cuda"


def resolve_model(cfg: Config) -> str:
    model = cfg["whisper_model"]
    local = cfg.path(model)
    if local.is_dir():
        if not (local / "model.bin").is_file() or not (local / "tokenizer.json").is_file():
            raise DigestError(
                "本地模型缺少 model.bin 或 tokenizer.json，请指定完整的 CTranslate2 模型目录。"
            )
        return str(local)
    if Path(model).is_absolute() or model.startswith((".", "~")):
        raise DigestError("本地 Whisper 模型目录不存在。")
    # v1 stored the unpacked snapshots here.
    legacy = cfg.cache_dir / "whisper-models" / f"Systran--faster-whisper-{model}"
    if all((legacy / name).is_file() for name in ("model.bin", "config.json", "tokenizer.json")):
        return str(legacy)
    return model


def asr_settings(cfg: Config) -> dict:
    model = resolve_model(cfg)
    settings = {
        name: cfg[name]
        for name in (
            "whisper_device",
            "whisper_compute_type",
            "whisper_language",
            "whisper_hotwords",
            "word_timestamps",
            "whisper_batch_size",
            "whisper_block_seconds",
        )
    }
    settings.update({"model": model, "version": 3})
    if Path(model).is_dir():
        settings["files"] = {
            file.name: [file.stat().st_size, file.stat().st_mtime_ns]
            for file in Path(model).iterdir()
            if file.is_file() and file.suffix in (".bin", ".json", ".txt")
        }
    return settings


def split_pcm(stream: BinaryIO, block_seconds: int) -> Iterator[tuple[int, bytes]]:
    """Cut near a quiet 100 ms frame at the end of each block. No gaps or padding."""
    import numpy as np

    size = RATE * block_seconds * 2
    carry = b""
    offset = 0
    while True:
        # Read one sample past the boundary. Avoid splitting an exactly-sized
        # last block and turning a quiet cut near its end into a tiny tail.
        data = carry + stream.read(size + 2 - len(carry))
        if not data:
            break
        if len(data) % 2:
            raise DigestError("PCM 数据不完整。")
        cut = len(data)
        if cut > size:
            cut = size
            frame = RATE // 10
            tail = np.frombuffer(data, dtype="<i2", count=cut // 2)[-5 * RATE :].reshape(-1, frame)
            energy = np.square(tail.astype("float32")).mean(axis=1)
            cut -= (len(energy) - int(energy.argmin())) * frame * 2 - frame
        yield offset, data[:cut]
        carry = data[cut:]
        offset += cut // 2


class Engine:
    """One lazily loaded model for a homogeneous batch. Explicit CUDA never runs on CPU."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.pipeline = None
        self.device = cfg["whisper_device"]
        self.compute = cfg["whisper_compute_type"]
        self.batch = cfg["whisper_batch_size"]

    def _load(self) -> None:
        prepare_cuda()
        if self.cfg.get("hf_endpoint"):
            os.environ.setdefault("HF_ENDPOINT", self.cfg["hf_endpoint"])
        try:
            import ctranslate2
            from faster_whisper import BatchedInferencePipeline, WhisperModel
            from faster_whisper.utils import download_model
        except (ImportError, OSError):
            raise DigestError('缺少语音依赖，请运行 python -m pip install ".[asr]"。') from None
        if self.device != "cpu":
            try:
                count = ctranslate2.get_cuda_device_count()
            except RuntimeError:
                count = 0
            self.device = select_device(self.device, count)
        if self.compute == "auto":
            self.compute = "float16" if self.device == "cuda" else "int8"
        if self.device == "cpu" and self.compute in ("float16", "int8_float16"):
            raise DigestError("CPU 请使用 --compute-type int8 或 auto。")
        model = resolve_model(self.cfg)
        if not Path(model).is_dir():
            # Prefer previously downloaded snapshots, including the standard HF cache.
            root = str(self.cfg.cache_dir / "huggingface")
            for cache in (root, None):
                try:
                    local = download_model(model, cache_dir=cache, local_files_only=True)
                    if (Path(local) / "model.bin").is_file() and (
                        Path(local) / "tokenizer.json"
                    ).is_file():
                        model = local
                        break
                except (ValueError, OSError, RuntimeError):
                    continue
            else:
                if self.cfg["local_files_only"]:
                    raise DigestError("本机未找到该模型。请传入已下载的 --model 目录或允许首次下载。")
                log("[转写] 获取 Whisper 模型，首次运行可能需要几分钟…")
                try:
                    model = download_model(model, cache_dir=root)
                except Exception:
                    raise DigestError("模型下载失败，请检查模型名称、网络或指定本机模型目录。") from None
        log(
            f"[转写] {Path(self.cfg['whisper_model']).name} · {self.device} / {self.compute} · batch {self.batch}"
        )
        model_obj = WhisperModel(
            model, device=self.device, compute_type=self.compute, local_files_only=True
        )
        self.pipeline = BatchedInferencePipeline(model=model_obj)

    def recognize(self, pcm: bytes, language: str | None) -> dict:
        try:
            import numpy as np
        except ImportError:
            raise DigestError('缺少语音依赖，请运行 python -m pip install ".[asr]"。') from None
        audio = np.frombuffer(pcm, dtype="<i2").astype("float32") / 32768
        while True:
            try:
                if self.pipeline is None:
                    self._load()
                iterator, info = self.pipeline.transcribe(
                    audio,
                    language=language,
                    beam_size=5,
                    vad_filter=True,
                    batch_size=self.batch,
                    without_timestamps=False,
                    word_timestamps=self.cfg["word_timestamps"],
                    hotwords=self.cfg["whisper_hotwords"] or None,
                )
                segments = []
                for seg in iterator:
                    start = max(0.0, round(seg.start, 3))
                    end = min(round(seg.end, 3), len(audio) / RATE)
                    if seg.text.strip() and end > start:
                        segments.append({"start": start, "end": end, "text": seg.text.strip()})
                return {
                    "language": info.language,
                    "segments": segments,
                    "device": self.device,
                    "compute_type": self.compute,
                    "batch_size": self.batch,
                }
            except (RuntimeError, ValueError, OSError) as exc:
                desc = str(exc).lower()
                oom = any(s in desc for s in ("out of memory", "alloc_failed", "failed to allocate"))
                if self.device == "cuda" and oom and self.batch > 1 and self.pipeline is not None:
                    self.batch = max(1, self.batch // 2)
                    log(f"[转写] 显存不足，仅重试当前块，batch 降至 {self.batch}。")
                    continue
                if self.device == "cuda":
                    raise DigestError(
                        "GPU 转写失败。检查 CUDA、cuDNN 和显存，"
                        "或显式使用 --device cpu --compute-type int8。"
                    ) from None
                raise DigestError("转写失败。请检查模型格式、语言、计算精度和可用内存。") from None


def transcribe_audio(
    audio_path: Path,
    *,
    cfg: Config | None = None,
    output_dir: Path | None = None,
    engine: Engine | None = None,
    force: bool = False,
    **overrides,
) -> dict:
    cfg = cfg or load_config()
    if overrides:
        cfg = cfg.override(
            whisper_language=overrides.get("language"),
            whisper_model=overrides.get("model_size"),
            whisper_batch_size=overrides.get("batch_size"),
        )
    directory = Path(output_dir or audio_path.parent)
    engine = engine or Engine(cfg)
    settings = asr_settings(cfg)
    started = time.monotonic()
    language = cfg["whisper_language"]
    if language == "auto":
        language = None
    segments = []
    duration = 0
    devices, computes, languages = set(), set(), set()
    try:
        with pcm_stream(audio_path, cfg) as stream:
            for index, (offset, pcm) in enumerate(split_pcm(stream, cfg["whisper_block_seconds"])):
                begin = offset / RATE
                duration = begin + len(pcm) / 2 / RATE
                key = fingerprint([settings, hashlib.sha256(pcm).hexdigest(), language])
                path = directory / ".checkpoints" / "asr" / f"{index:05d}.json"
                block = {} if force else cached(path)
                if (
                    block.get("key") == key
                    and isinstance(block.get("data"), dict)
                    and block.get("checksum") == fingerprint(block["data"])
                ):
                    result = block["data"]
                    log(f"[转写] 复用块 {index + 1} · {timestamp(begin)}")
                else:
                    log(f"[转写] 块 {index + 1} · {timestamp(begin)} – {timestamp(duration)}")
                    result = engine.recognize(pcm, language)
                    write_json(path, {"key": key, "checksum": fingerprint(result), "data": result})
                devices.add(result["device"])
                computes.add(result["compute_type"])
                if result["segments"]:
                    languages.add(result["language"])
                    language = language or result["language"]
                for item in result["segments"]:
                    segments.append({**item, "start": begin + item["start"], "end": begin + item["end"]})
    except ImportError:
        raise DigestError('缺少语音依赖，请运行 python -m pip install ".[asr]"。') from None
    elapsed = time.monotonic() - started
    result = normalize(
        {
            "audio_path": audio_path.name,
            "duration": round(duration, 3),
            "language": ",".join(sorted(languages)),
            "device": ",".join(sorted(devices)),
            "compute_type": ",".join(sorted(computes)),
            "model": Path(cfg["whisper_model"]).name,
            "elapsed_seconds": round(elapsed, 3),
            "realtime_factor": round(elapsed / duration, 4) if duration else 0,
            "segments": segments,
        }
    )
    export_transcript(result, directory)
    log(f"[转写] {len(segments)} 条 · 录音 {timestamp(duration)} · 用时 {elapsed:.1f} 秒")
    return result


if __name__ == "__main__":
    transcribe_audio(Path(sys.argv[1]), output_dir=Path(sys.argv[2]) if len(sys.argv) > 2 else None)
