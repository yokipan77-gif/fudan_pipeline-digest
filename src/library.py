"""User-requested cross-lesson text search. No model, network, or directory recursion."""

from __future__ import annotations

import html
import json
from pathlib import Path
from string import Template
from urllib.parse import quote

from .common import DigestError, fingerprint, log, read_json, timestamp, write_text
from .jobs import job_lock
from .labels import Labels
from .render_html import ASSETS, report_key
from .transcript import load_transcript

_MARKER = '<meta name="generator" content="Pipeline Digest Library">'


def _regular(path: Path, root: Path) -> bool:
    return path.is_file() and not path.is_symlink() and path.resolve().parent == root


def _lesson(directory: Path) -> dict:
    for name in ("summary.html", "transcript.json", "summary.json"):
        if not _regular(directory / name, directory):
            raise DigestError("单节报告或转写不完整。")
    with job_lock(directory):
        summary = read_json(directory / "summary.json")
        transcript = load_transcript(directory / "transcript.json")
        if not isinstance(summary, dict) or not isinstance(summary.get("final"), dict):
            raise DigestError("笔记结构不完整。")
        expected = fingerprint([transcript["segments"], transcript["duration"]])
        if summary.get("transcript_id") and summary["transcript_id"] != expected:
            raise DigestError("转写已经改变，请先 --resume。")
        key = report_key(expected, summary["final"])
        # Check that the target HTML uses the same zero-based segment numbering.
        with (directory / "summary.html").open(encoding="utf-8") as report:
            if f'<body data-key="{key}">' not in report.read(131072):
                raise DigestError("报告已过期或不兼容，请先 --render。")
        meta = summary.get("meta") or {}
        return {
            "title": str(meta.get("sub_title") or directory.name),
            "course": str(meta.get("course_title") or ""),
            "path": quote(directory.name, safe="") + "/summary.html",
            "duration": timestamp(transcript["duration"]),
            "rows": [[timestamp(s["start"]), s["text"]] for s in transcript["segments"]],
        }


def build_library(directory: Path, language: str = "zh") -> tuple[Path, int]:
    root = directory.expanduser().resolve()
    if not root.is_dir():
        raise DigestError("请选择包含多份单节笔记的上级目录。")
    target = root / "library.html"
    log("[资料库] 索引内含逐字稿全文，请妥善保管。仅检查当前目录的直接子目录。")
    lessons, skipped = [], 0
    with job_lock(root):
        if target.exists() or target.is_symlink():
            if not _regular(target, root):
                raise DigestError("library.html 位置不可用。")
            with target.open(encoding="utf-8", errors="replace") as page:
                if _MARKER not in page.read(1024):
                    raise DigestError("已有其他 library.html，已保留原文件。请先选用其他目录。")
        for path in sorted(root.iterdir(), key=lambda p: p.name.casefold()):
            if (
                path.name.startswith(".")
                or path.is_symlink()
                or not path.is_dir()
                or path.resolve() != path
                or not (path / "summary.html").exists()
            ):
                continue
            try:
                lessons.append(_lesson(path))
            except (DigestError, OSError, TypeError, AttributeError, ValueError) as exc:
                skipped += 1
                reason = str(exc) if isinstance(exc, DigestError) else "请检查笔记目录。"
                log(f"[资料库] 跳过 {path.name} · {reason}")
        if not lessons:
            raise DigestError("没有可索引的单节报告。请选择包含多个新版笔记目录的那一级文件夹。")
        raw = json.dumps(lessons, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
        t = Labels(language)
        template = Template((ASSETS / "library.html").read_text(encoding="utf-8"))
        write_text(
            target,
            template.substitute(
                marker=_MARKER,
                icons=(ASSETS / "icons.svg").read_text(encoding="utf-8"),
                data=raw,
                lang=t.lang,
                heading=t("跨课检索"),
                placeholder=t("搜索所有课程的标题和逐字稿"),
                search_label=t("检索课程"),
                no_script=t("请在启用 JavaScript 的浏览器中打开本地索引。"),
                more=t("显示前 3 条，打开本节可搜索全部原文。"),
                empty=t("没有匹配的内容，请换个关键词。"),
                hint=t("输入关键词，点击原句打开对应节次和时间。"),
                privacy=t("此文件包含完整逐字稿，请保存在本机。"),
                total=t.lessons(len(lessons)),
                segments=t.segments(sum(len(item["rows"]) for item in lessons)),
                name=html.escape(root.name),
            ),
        )
    log(f"[资料库] 已索引 {len(lessons)} 节，跳过 {skipped} 节。")
    return target, skipped
