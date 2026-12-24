"""Normalize v1 JSON, SRT and WebVTT. Keep the original medium untouched."""

from __future__ import annotations

import html
import math
import re
from pathlib import Path

from .common import DigestError, read_json, timestamp, write_json, write_text

SUBTITLES = {".srt", ".vtt", ".json"}
_CLOCK = r"(?:(?:\d+):)?[0-5]?\d:[0-5]\d(?:[.,]\d{1,3})?"
_CUE = re.compile(rf"^\s*({_CLOCK})\s+-->\s+({_CLOCK})(?:[ \t].*)?$")
_CUE_TAG = re.compile(r"</?(?:b|i|u|ruby|rt|lang|c|v)(?:[ .][^>]*)?>|<" + _CLOCK + r">", re.I)


def seconds(value: str | float | int) -> float:
    if isinstance(value, bool):
        raise ValueError
    if isinstance(value, str) and ":" in value:
        if not re.fullmatch(_CLOCK, value):
            raise ValueError
        parts = value.replace(",", ".").split(":")
        value = sum(float(item) * 60**i for i, item in enumerate(reversed(parts)))
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise ValueError
    return number


def normalize(data: dict) -> dict:
    if not isinstance(data, dict) or not isinstance(data.get("segments"), list):
        raise DigestError("转写 JSON 需要 segments 数组，每项包含 start、end、text。")
    segments: list[dict] = []
    previous = 0.0
    for i, s in enumerate(data["segments"], 1):
        try:
            start, end = seconds(s["start"]), seconds(s["end"])
            if start < previous or end < start or not isinstance(s["text"], str):
                raise ValueError
            text = " ".join(s["text"].split())
        except (TypeError, ValueError, KeyError, OverflowError) as exc:
            raise DigestError(f"第 {i} 条转写无效。检查文本、起止时间及顺序。") from exc
        if not text:
            continue
        previous = start
        start = round(start, 3)
        end = max(round(end, 3), round(start + 0.001, 3))
        segments.append({"i": len(segments), "start": start, "end": end, "text": text})
    if not segments:
        raise DigestError("没有有效语音或字幕，请检查音轨、语言和输入文件。")
    try:
        duration = max(seconds(data.get("duration") or 0), max(s["end"] for s in segments))
    except (TypeError, ValueError, OverflowError) as exc:
        raise DigestError("转写 duration 必须为非负秒数。") from exc
    return {**data, "duration": duration, "segments": segments}


def parse_cues(text: str) -> dict:
    cues = []
    for number, block in enumerate(re.split(r"\n[ \t]*\n+", text.lstrip("\ufeff").strip()), 1):
        lines = block.strip().splitlines()
        if not lines or lines[0].split()[0] in {"WEBVTT", "NOTE", "STYLE", "REGION"}:
            continue
        index = 0 if "-->" in lines[0] else 1
        match = _CUE.match(lines[index]) if index < len(lines) else None
        if not match:
            raise DigestError(f"字幕块 {number} 缺少有效时间轴，请检查 SRT / VTT 格式。")
        body = html.unescape(_CUE_TAG.sub("", " ".join(lines[index + 1 :])))
        cues.append({"start": seconds(match[1]), "end": seconds(match[2]), "text": body})
    return normalize({"segments": cues, "device": "import", "model": "字幕"})


def load_transcript(path: Path) -> dict:
    if path.suffix.lower() == ".json":
        return normalize(read_json(path))
    try:
        return parse_cues(path.read_text(encoding="utf-8-sig"))
    except UnicodeError as exc:
        raise DigestError("请将字幕另存为 UTF-8 再试。") from exc


def export_transcript(transcript: dict, directory: Path, *, save_json: bool = True) -> None:
    if save_json:
        write_json(directory / "transcript.json", transcript)
    plain, srt, vtt = [], [], ["WEBVTT\n\n"]
    for i, seg in enumerate(transcript["segments"], 1):
        start, end, body = seg["start"], seg["end"], seg["text"]
        plain.append(f"[{timestamp(start)} → {timestamp(end)}] {body}\n")
        for target, sep in ((srt, ","), (vtt, ".")):
            a, b = timestamp(start, precision=sep), timestamp(end, precision=sep)
            if sep == ",":
                target.append(f"{i}\n")
            target.append(f"{a} --> {b}\n{html.escape(body, quote=False)}\n\n")
    for extension, lines in (("txt", plain), ("srt", srt), ("vtt", vtt)):
        write_text(directory / f"transcript.{extension}", "".join(lines))
