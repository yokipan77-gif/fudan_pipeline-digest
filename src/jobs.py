"""A job owns one directory. Every reusable stage must match its inputs and its outputs."""

from __future__ import annotations

import contextlib
import os
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from . import download, icourse_api, render_html, summarize, transcribe
from .common import (
    DigestError,
    cached,
    file_id,
    fingerprint,
    log,
    read_json,
    slug,
    write_json,
)
from .config import Config
from .transcript import SUBTITLES, export_transcript, load_transcript


@contextlib.contextmanager
def job_lock(directory: Path):
    """An OS lock is released on crash, so a forced stop never creates a stale lock."""
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".digest.lock").open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise DigestError("同一个任务正在运行或无法锁定输出目录。") from None
        yield


@dataclass(frozen=True)
class Source:
    kind: str
    name: str
    uid: str
    file: Path | None = None
    url: str = ""
    course: str = ""
    sub: str = ""

    @classmethod
    def local(cls, path: Path) -> Source:
        path = Path(path).expanduser().resolve()
        if not path.is_file() or path.suffix.lower() not in download.MEDIA_EXTENSIONS | SUBTITLES:
            raise DigestError("文件不存在或格式不支持。请选择本地音视频、SRT、VTT 或转写 JSON。")
        kind = "subtitle" if path.suffix.lower() in SUBTITLES else "file"
        uid = fingerprint([kind, os.path.normcase(str(path))])
        return cls(kind, path.stem, uid, file=path)

    @classmethod
    def direct(cls, url: str) -> Source:
        download.check_https(url)
        return cls("url", "网络媒体", fingerprint(["url", url]), url=url)

    @classmethod
    def icourse(cls, course: str, sub: str, tenant: str) -> Source:
        url = icourse_api.livingroom_url(course, sub, tenant)
        return cls(
            "icourse", f"节次 {sub}", fingerprint(["icourse", url]), url=url, course=course, sub=sub
        )

    def directory(self, root: Path) -> Path:
        if self.kind == "icourse":
            return root / f"lesson-{slug(self.sub, 32)}-{self.uid[:10]}"
        return root / f"{slug(self.name)}-{self.uid[:10]}"

    @property
    def kept_name(self) -> str:
        if self.kind == "icourse":
            return "video.mp4"
        ext = Path(urlsplit(self.url).path).suffix.lower()
        return "source" + (ext if ext in download.MEDIA_EXTENSIONS else ".media")


@dataclass
class Options:
    audio_format: str = "opus"
    keep: bool = False
    force: str = ""
    skip_summary: bool = False
    title: str | None = None


def _valid(path: Path, record: dict, key: str) -> bool:
    return (
        isinstance(record, dict)
        and record.get("key") == key
        and path.is_file()
        and path.stat().st_size > 0
        and record.get("sha256") == file_id(path)
    )


def _record(path: Path, key: str) -> dict:
    return {"key": key, "sha256": file_id(path), "name": path.name}


def course_root(cfg: Config, course: str) -> Path:
    return (
        cfg.output_dir
        / f"icourse-{slug(cfg['tenant_code'], 12)}-{slug(course, 40)}-{fingerprint(course)[:6]}"
    )


_COURSES = {
    "zh": {"subtitle": "导入字幕", "file": "本地音视频", "url": "在线音视频"},
    "en": {"subtitle": "Imported captions", "file": "Local recording", "url": "Online recording"},
}


class Runner:
    def __init__(
        self, cfg: Config, options: Options, browser: Callable[[], icourse_api.ICourse] | None = None
    ):
        self.cfg = cfg
        self.options = options
        self.get_browser = browser
        self.engine = None

    def run(self, source: Source, root: Path) -> Path:
        directory = source.directory(root)
        with job_lock(directory):
            state_path = directory / "state.json"
            state = cached(state_path)
            if state and state.get("source") != source.uid:
                raise DigestError("目录属于其他任务，请指定新的 --output-dir。")
            state.update(source=source.uid, kind=source.kind, version=2)
            meta_path = directory / "meta.json"
            meta = cached(meta_path)
            if source.kind == "icourse":
                if self.get_browser is None:
                    raise DigestError("icourse 任务缺少浏览器会话。")
                if not meta or self.options.force == "download":
                    meta = self.get_browser().metadata(source.course, source.sub)
            else:
                meta = {
                    "sub_title": "Online recording"
                    if source.kind == "url" and self.cfg["output_language"] == "en"
                    else source.name,
                    "course_title": _COURSES[self.cfg["output_language"]][source.kind],
                }
            if self.options.title:
                meta["sub_title"] = self.options.title
            write_json(meta_path, meta)
            write_json(state_path, state)
            log(f"[任务] {directory.name}")
            if source.kind == "subtitle":
                transcript = load_transcript(source.file)
                # Don't propagate arbitrary top-level metadata/paths from imported documents.
                tr = {k: transcript[k] for k in ("duration", "segments")}
                tr.update(model="字幕", device="import")
                export_transcript(tr, directory)
                state["transcript"] = _record(directory / "transcript.json", file_id(source.file))
                write_json(state_path, state)
            else:
                audio = self._prepare_media(source, directory, state)
                self._transcribe(audio, directory, state)
            return self._finish(directory, meta)

    def _prepare_media(self, source: Source, directory: Path, state: dict) -> Path:
        opts = self.options
        audio = directory / f"audio.{opts.audio_format}"
        media = directory / source.kept_name
        local = source.kind == "file"
        key = fingerprint(
            [file_id(source.file) if local else source.uid, opts.audio_format, "mono16/v2"]
        )
        force = opts.force == "download"
        if (
            not force
            and _valid(audio, state.get("audio"), key)
            and (local or not opts.keep or _valid(media, state.get("media"), source.uid))
        ):
            log(f"[音轨] 复用 {audio.name}")
            return audio

        download.ffmpeg(self.cfg)
        have_media = not local and not force and _valid(media, state.get("media"), source.uid)
        with tempfile.TemporaryDirectory(dir=directory, prefix=".media-") as temp:
            input_path = source.file if local else media
            if not local and not have_media:
                input_path = Path(temp) / source.kept_name
                if source.kind == "icourse":
                    self.get_browser().download(source.course, source.sub, input_path)
                else:
                    download.download_https(source.url, input_path)
            download.extract_audio(input_path, audio, self.cfg)
            if not local and not have_media:
                if opts.keep:
                    input_path.replace(media)
                    state["media"] = _record(media, source.uid)
                else:
                    state.pop("media", None)
        state["audio"] = _record(audio, key)
        state.pop("transcript", None)
        write_json(directory / "state.json", state)
        return audio

    def _transcribe(self, audio: Path, directory: Path, state: dict) -> None:
        key = fingerprint([file_id(audio), transcribe.asr_settings(self.cfg)])
        transcript = directory / "transcript.json"
        force = self.options.force == "transcribe"
        if not force and _valid(transcript, state.get("transcript"), key):
            log("[转写] 复用经过校验的逐字稿。")
            export_transcript(load_transcript(transcript), directory, save_json=False)
            return
        if self.engine is None:
            self.engine = transcribe.Engine(self.cfg)
        transcribe.transcribe_audio(
            audio, cfg=self.cfg, output_dir=directory, engine=self.engine, force=force
        )
        if self.cfg["mode"] == "local":
            self.engine = None  # free VRAM for a local chat model
        state["transcript"] = _record(transcript, key)
        write_json(directory / "state.json", state)

    def _finish(self, directory: Path, meta: dict) -> Path:
        if not self.options.skip_summary:
            summarize.summarize_transcript(
                directory / "transcript.json",
                cfg=self.cfg,
                output_dir=directory,
                meta=meta,
                force=self.options.force == "summary",
            )
        return render(directory)

    def resume(self, directory: Path) -> Path:
        """Explicit, source-independent restart. Preserve edits to existing transcripts."""
        directory = directory.resolve()
        transcript = directory / "transcript.json"
        audio_paths = [directory / "audio.opus", directory / "audio.wav"]
        if not transcript.is_file() and not any(p.is_file() for p in audio_paths):
            raise DigestError("续跑目录内应有 transcript.json、audio.opus 或 audio.wav。")
        with job_lock(directory):
            state = cached(directory / "state.json")
            meta = (
                cached(directory / "meta.json")
                or cached(directory / "summary.json").get("meta")
                or {"sub_title": directory.name}
            )
            kind = state.get("kind")
            if kind in _COURSES["zh"] and meta.get("course_title") in (
                c[kind] for c in _COURSES.values()
            ):
                meta["course_title"] = _COURSES[self.cfg["output_language"]][kind]
                write_json(directory / "meta.json", meta)
            # A replaced audio track invalidates the old transcript even if the
            # new ASR was interrupted before the final transcript was committed.
            awaiting_asr = bool(state.get("audio")) and not state.get("transcript")
            if awaiting_asr or not transcript.is_file() or self.options.force == "transcribe":
                audio = next(
                    (p for p in audio_paths if p.name == state.get("audio", {}).get("name")), None
                )
                audio = audio or next((p for p in audio_paths if p.is_file()), None)
                if audio is None or not audio.is_file():
                    raise DigestError("要重做转写，请在本节目录中保留原音轨。")
                self._transcribe(audio, directory, state)
            else:
                export_transcript(load_transcript(transcript), directory, save_json=False)
            return self._finish(directory, meta)


def render(directory: Path) -> Path:
    return render_html.render_html(
        directory / "summary.json", directory / "transcript.json", directory / "summary.html"
    )


def demo(root: Path, language: str = "zh") -> Path:
    sample = Path(__file__).with_name("sample")
    if language == "en":
        directory = root / "demo-en"
        with job_lock(directory):
            state = directory / "state.json"
            if cached(state).get("kind") != "demo-en" and any(
                p.name != ".digest.lock" for p in directory.iterdir()
            ):
                raise DigestError("demo-en 目录里已有其他文件，请换一个 --output-dir。")
            write_json(state, {"kind": "demo-en"})
            meta = {
                "sub_title": "Simpson's paradox",
                "course_title": "Fictional statistics lecture · Selected passages",
            }
            write_json(directory / "meta.json", meta)
            export_transcript(load_transcript(sample / "simpsons-paradox.en.json"), directory)
            summarize.summarize_transcript(
                directory / "transcript.json", cfg=Config({"output_language": "en"}), meta=meta
            )
            return render(directory)
    directory = root / "demo"
    with job_lock(directory):
        if (directory / "summary.json").exists() and cached(directory / "summary.json").get(
            "mode"
        ) != "demo":
            raise DigestError("demo 目录里已有其他笔记，请换一个 --output-dir。")
        for name in ("summary.json", "transcript.json"):
            write_json(directory / name, read_json(sample / name))
        summary = read_json(directory / "summary.json")
        write_json(directory / "meta.json", summary["meta"])
        write_json(directory / "section_notes.json", summary["section_notes"])
        export_transcript(load_transcript(directory / "transcript.json"), directory, save_json=False)
        return render(directory)


def migrate_v1(directory: Path, root: Path) -> Path:
    """Explicit copy-in migration with no changes to v1 outputs."""
    directory = directory.resolve()
    name = f"{slug(directory.name)}-{fingerprint(str(directory))[:10]}"
    target = root / "migrated" / name
    if not all((directory / f).is_file() for f in ("summary.json", "transcript.json")):
        raise DigestError("旧版目录必须包含 summary.json 和 transcript.json。")
    if target.exists():
        raise DigestError("已迁移过这个目录，可使用 --render 或指定新输出目录。")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        work = Path(temp) / name
        work.mkdir()
        for file in ("summary.json", "meta.json", "transcript.json", "audio.opus", "audio.wav"):
            if (directory / file).is_file():
                shutil.copyfile(directory / file, work / file)
        export_transcript(load_transcript(work / "transcript.json"), work, save_json=False)
        render(work)
        work.rename(target)
    return target / "summary.html"
