"""Atomic artifacts, stable fingerprints and user-facing diagnostics."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import tempfile
import unicodedata
from collections.abc import Iterator
from contextvars import ContextVar
from pathlib import Path
from typing import Any

reporter: ContextVar = ContextVar("reporter", default=None)


class DigestError(Exception):
    """Messages may be shown in the CLI, desktop app and batch log. No secrets."""


def log(message: str) -> None:
    callback = reporter.get()
    if callback is not None:
        callback(message)
    else:
        print(message, flush=True)


def fingerprint(value: Any) -> str:
    payload = json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def file_id(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@contextlib.contextmanager
def atomic_path(target: Path) -> Iterator[Path]:
    """Expose a unique sibling with the real extension for ffmpeg, then commit."""
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".tmp-", suffix=target.suffix, dir=target.parent)
    os.close(fd)
    temp = Path(name)
    try:
        yield temp
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)


def write_text(path: Path, text: str) -> None:
    with atomic_path(path) as temp:
        temp.write_text(text, encoding="utf-8", newline="\n")


def write_json(path: Path, value: Any) -> None:
    write_text(path, json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise DigestError(f"无法读取 {path.name}，请检查路径和 UTF-8 JSON 格式。") from exc


def cached(path: Path, expected: type = dict):
    """Treat corrupt / incompatible checkpoints as cache misses."""
    try:
        value = read_json(path)
        if isinstance(value, expected):
            return value
    except DigestError:
        pass
    return expected()


def slug(text: str, limit: int = 48) -> str:
    # Avoid conflicting with Windows device names, path traversal or NTFS streams.
    text = unicodedata.normalize("NFKC", str(text))
    text = re.sub(r'[\x00-\x1f\\/:*?"<>|\s]+', "_", text).strip(" ._")
    text = text[:limit].rstrip(" ._") or "untitled"
    if re.match(r"^(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])(?:\.|$)", text, re.I):
        text = "_" + text
    return text


def timestamp(seconds: float | str, *, precision: str = "") -> str:
    ms = max(0, round(float(seconds) * 1000))
    h, rest = divmod(ms // 1000, 3600)
    m, s = divmod(rest, 60)
    clock = f"{m:02d}:{s:02d}"
    if h or precision:
        clock = f"{h:02d}:" + clock
    return clock + (f"{precision}{ms % 1000:03d}" if precision else "")


def public_error(exc: Exception) -> str:
    if isinstance(exc, DigestError):
        return str(exc)
    if isinstance(exc, OSError):
        return f"文件或设备不可用（{type(exc).__name__}），请检查权限、空间和文件占用。"
    # Third-party exceptions can contain media URLs, full HTTP bodies or keys.
    return f"处理失败（{type(exc).__name__}）。请运行 --doctor 并检查输入。"
