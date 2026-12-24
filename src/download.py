"""Bounded-memory HTTPS transfers and local-only ffmpeg operations."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from .common import DigestError, atomic_path, log
from .config import Config

MEDIA_EXTENSIONS = {
    ".mp4",
    ".mkv",
    ".m4v",
    ".mov",
    ".webm",
    ".avi",
    ".flv",
    ".ts",
    ".wav",
    ".mp3",
    ".mpga",
    ".oga",
    ".opus",
    ".ogg",
    ".m4a",
    ".flac",
    ".aac",
    ".wma",
}
_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# No playlists, concat demuxer, network protocols, or references to neighboring files.
_FORMATS = "mov,matroska,webm,avi,flv,mpeg,mpegts,mp3,wav,ogg,flac,aac,asf"


def ffmpeg(cfg: Config) -> str:
    setting = cfg["ffmpeg_path"]
    if setting not in ("auto", "ffmpeg"):
        executable = cfg.path(setting)
        if executable.is_file():
            return str(executable)
        raise DigestError("找不到 ffmpeg_path 指定的程序，请检查配置或改为 auto。")
    if setting == "auto":
        try:
            from imageio_ffmpeg import get_ffmpeg_exe

            return get_ffmpeg_exe()
        except (ImportError, RuntimeError):
            pass
    # Some Python toolchains shadow the system binary with an obsolete ffmpeg.
    for folder in os.get_exec_path():
        candidate = shutil.which("ffmpeg", path=folder)
        if not candidate:
            continue
        try:
            info = subprocess.check_output(
                [candidate, "-version"], timeout=5, stderr=subprocess.DEVNULL, creationflags=_FLAGS
            )
            match = re.search(rb"libavformat\s+(\d+)", info)
            if match and int(match[1]) >= 58:
                return str(Path(candidate).resolve())
        except (OSError, subprocess.SubprocessError):
            continue
    raise DigestError("没有找到可用的 FFmpeg，请安装 .[asr] 或指定 ffmpeg_path。")


def check_https(url: str) -> None:
    try:
        parts = urlsplit(url)
        if (
            parts.scheme == "https"
            and parts.hostname
            and parts.username is None
            and parts.port != 0
            and "\\" not in url
            and not re.search(r"[\x00-\x20]", url)
        ):
            return
    except ValueError:
        pass
    raise DigestError("媒体直链须为 HTTPS，不能含用户名、密码或空白。")


class NoRedirect(HTTPRedirectHandler):
    """Never auto-forward sensitive requests. Media redirects are checked individually."""

    def redirect_request(self, *args, **kwargs):
        return None


def write_media(target: Path, chunks: Iterable[bytes], length: int = 0) -> None:
    last = time.monotonic()
    written = 0
    with atomic_path(target) as temp:
        with temp.open("wb") as stream:
            for chunk in chunks:
                if not chunk:
                    continue
                if not written and chunk[:128].lstrip().lower().startswith(
                    (b"<!doctype", b"<html", b"#extm3u", b"<?xml", b"{")
                ):
                    raise DigestError("收到网页或清单，请确认登录状态并使用可直接访问的音视频文件。")
                written += stream.write(chunk)
                if time.monotonic() - last >= 3:
                    pct = f" · {written / length:.0%}" if length else ""
                    log(f"[下载] {written / 1048576:.1f} MiB{pct}")
                    last = time.monotonic()
        if not written or (length and written != length):
            raise DigestError(f"下载不完整（收到 {written} 字节，预期 {length}），请重试。")


def download_https(url: str, target: Path) -> None:
    """Direct file only. Do not read browser state, .netrc or environment proxies."""
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        for _ in range(6):
            check_https(url)
            req = Request(url, headers={"User-Agent": "Fudan-Digest/2", "Accept-Encoding": "identity"})
            try:
                response = opener.open(req, timeout=90)
            except HTTPError as exc:
                with exc:
                    if exc.code in {301, 302, 303, 307, 308} and exc.headers.get("Location"):
                        url = urljoin(url, exc.headers["Location"])
                        continue
                    raise DigestError(
                        f"媒体下载 HTTP {exc.code}，请检查直链有效期和访问权限。"
                    ) from None
            with response:
                if response.status != 200 or response.headers.get_content_type().startswith("text/"):
                    raise DigestError("需要完整的媒体文件，普通网页请先取得获准的文件或字幕。")
                length = int(response.headers.get("Content-Length") or 0)
                write_media(target, iter(lambda stream=response: stream.read(1 << 20), b""), length)
                return
        raise DigestError("媒体链接重定向次数过多，请使用最终文件地址。")
    except DigestError:
        raise
    except Exception:
        raise DigestError("无法完成 HTTPS 下载，请检查网络、直链和可用磁盘空间。") from None


def _decode(cfg: Config, source: Path) -> list[str]:
    return [
        ffmpeg(cfg),
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-xerror",
        "-protocol_whitelist",
        "file,pipe",
        "-format_whitelist",
        _FORMATS,
        "-i",
        str(source.resolve()),
        "-map",
        "0:a:0",
        "-vn",
        "-sn",
        "-dn",
        "-map_metadata",
        "-1",
        "-ar",
        "16000",
        "-ac",
        "1",
    ]


def extract_audio(source: Path, target: Path, cfg: Config) -> None:
    codec = (
        ["-c:a", "libopus", "-b:a", "32k", "-application", "voip"]
        if target.suffix == ".opus"
        else ["-c:a", "pcm_s16le"]
    )
    log(f"[音轨] FFmpeg → {target.name}")
    with atomic_path(target) as temp:
        result = subprocess.run(
            [*_decode(cfg, source), *codec, "-y", str(temp)], capture_output=True, creationflags=_FLAGS
        )
        if result.returncode or temp.stat().st_size < 80:
            raise DigestError(
                "FFmpeg 提取失败。请检查音轨、文件完整性和编码器，或重试 --audio-format wav。"
            )


@contextmanager
def pcm_stream(audio: Path, cfg: Config) -> Iterator:
    """Yield a pipe, not the whole decoded lecture. Close the child even on Ctrl+C."""
    command = [*_decode(cfg, audio), "-f", "s16le", "-c:a", "pcm_s16le", "pipe:1"]
    with subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=_FLAGS
    ) as proc:
        try:
            yield proc.stdout
            if proc.wait() != 0:
                raise DigestError("音轨解码中断，请检查文件完整性。")
        finally:
            if proc.poll() is None:
                proc.kill()
