"""Render a portable, offline notebook. Treat all model and transcript text as untrusted."""

from __future__ import annotations

import html
import re
import sys
from datetime import datetime
from pathlib import Path
from string import Template

from . import __version__
from .common import DigestError, fingerprint, read_json, timestamp, write_text
from .icourse_api import livingroom_url, parse_livingroom_url
from .labels import Labels
from .transcript import load_transcript, seconds

ASSETS = Path(__file__).with_name("assets")
MODES = {
    "demo": "虚构示例",
    "extractive": "本地原文摘录",
    "local": "本机 AI",
    "ai": "云端 AI",
    "transcript": "仅转写",
    "legacy": "历史笔记",
}


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def icon(name: str) -> str:
    return f'<svg class="icon" aria-hidden="true"><use href="#i-{name}"></use></svg>'


def _asset(name: str) -> str:
    return (ASSETS / name).read_text(encoding="utf-8")


def _source_url(meta: dict) -> str:
    try:
        ids = parse_livingroom_url(str(meta.get("source_url") or ""))
    except DigestError:
        return ""
    return livingroom_url(ids["course_id"], ids["sub_id"], ids["tenant_code"])


def _chapters(summary: dict, duration: float) -> list[dict]:
    t = Labels(summary.get("output_language"))
    final = summary["final"]
    outlines = final.get("chapter_outline") or []
    chapters = []
    for i, note in enumerate(summary.get("section_notes") or []):
        if not isinstance(note, dict) or note.get("_error"):
            continue
        title = note.get("section_title") or t("第 {} 节").format(i + 1)
        start = seconds(note.get("_chunk_start", 0))
        bullets = note.get("summary_bullets") or []
        starts, methods = note.get("source_starts") or [], note.get("source_methods") or []
        points = []
        for j, bullet in enumerate(bullets):
            ts = seconds(starts[j]) if j < len(starts) else start
            label = methods[j] if j < len(methods) else "chapter"
            points.append((str(bullet), min(ts, duration), label))
        chapters.append(
            {
                "start": min(start, duration),
                "title": str(title),
                "points": points,
                "examples": note.get("examples") or [],
                "questions": note.get("open_questions") or [],
                "concepts": note.get("concepts") or [],
            }
        )
    if not chapters:
        for item in outlines:
            if not isinstance(item, dict):
                continue
            try:
                start = seconds(item.get("start", item.get("ts", 0)))
            except (TypeError, ValueError):
                start = 0
            points = [(item["abstract"], start, "chapter")] if item.get("abstract") else []
            chapters.append(
                {
                    "start": min(start, duration),
                    "title": str(item.get("title") or t("章节")),
                    "points": points,
                    "examples": [],
                    "questions": [],
                    "concepts": [],
                }
            )
    return chapters


def _cue(t: Labels, start: float, method: str = "chapter") -> str:
    help_text = {"literal": "定位原句", "suggested": "近似定位，需核对原文", "chapter": "定位本节开头"}
    hint = t(help_text.get(method, help_text["chapter"]))
    prefix = "≈ " if method == "suggested" else ""
    return (
        f'<button class="cue" type="button" data-seek="{start}" title="{hint}" '
        f'aria-label="{hint} {timestamp(start)}">{prefix}{timestamp(start)}</button>'
    )


def _list(items: list) -> str:
    return "<ul>" + "".join(f"<li>{esc(item)}</li>" for item in items) + "</ul>"


def _format_questions(final: dict) -> list[tuple[str, str]]:
    rows = []
    for q in final.get("self_check_questions") or []:
        if isinstance(q, dict):
            rows.append((str(q.get("question", "")), str(q.get("answer") or "")))
        elif q:
            rows.append((str(q), ""))
    return rows


def report_key(transcript_id: str, final: dict) -> str:
    return fingerprint([transcript_id, _format_questions(final)])[:20]


def _format_concepts(final: dict) -> list[tuple[str, str]]:
    return [
        (c.get("term") or "", c.get("explanation") or "") if isinstance(c, dict) else (str(c), "")
        for c in final.get("key_concepts") or []
    ]


def _markdown(value) -> str:
    # Keep generated text inert in common Markdown renderers.
    value = " ".join(str(value).split())
    return re.sub(r"([\\\[\]_*!\x60|#])", r"\\\1", html.escape(value, quote=False))


def markdown(summary: dict, transcript: dict, chapters: list[dict]) -> str:
    t = Labels(summary.get("output_language"))
    meta = summary["meta"]
    final = summary["final"]
    title = _markdown(meta.get("sub_title") or t("课堂笔记"))
    course = _markdown(meta.get("course_title") or "")
    lines = [
        f"# {title}",
        "",
        " · ".join(
            filter(
                None,
                [
                    course,
                    timestamp(transcript["duration"]),
                    t(MODES.get(summary.get("mode"), "历史笔记")),
                ],
            )
        ),
        "",
    ]
    if _source_url(meta):
        lines.extend([f"[{t('返回课程')}]({_source_url(meta)})", ""])
    for name in ("core_purpose", "overall_summary"):
        if final.get(name):
            lines.extend([_markdown(final[name]), ""])
    if final.get("key_concepts"):
        lines += ["## " + t("关键概念"), ""]
        lines += [
            f"- **{_markdown(term)}**　{_markdown(desc)}" for term, desc in _format_concepts(final)
        ]
        lines.append("")
    if summary.get("mode") in ("ai", "local"):
        lines += ["> " + t("AI 笔记请对照原文。≈ 表示建议位置。"), ""]
    if summary.get("mode") == "legacy" and final.get("chapter_outline"):
        lines.extend(["## " + t("章节大纲"), ""])
        lines += [
            f"- {_markdown(c.get('ts', ''))}　{_markdown(c.get('title', ''))}　"
            f"{_markdown(c.get('abstract', ''))}"
            for c in final["chapter_outline"]
            if isinstance(c, dict)
        ]
        lines.append("")
    for chapter in chapters:
        lines += [f"## {timestamp(chapter['start'])}　{_markdown(chapter['title'])}", ""]
        for point, start, method in chapter["points"]:
            approx = "≈ " if method == "suggested" else ""
            lines.append(f"- [{approx}{timestamp(start)}] {_markdown(point)}")
        for name, items in (
            ("术语", chapter["concepts"]),
            ("例子", chapter["examples"]),
            ("待思考", chapter["questions"]),
        ):
            if items:
                lines.append(f"- {t(name)}　" + " · ".join(map(_markdown, items)))
        lines.append("")
    for title, field in (("课堂例子", "key_examples"), ("补充", "notes_to_lecturer")):
        if final.get(field):
            lines += [f"## {t(title)}", "", *["- " + _markdown(e) for e in final[field]], ""]
    if final.get("self_check_questions"):
        lines += ["## " + t("自测"), ""]
        for q, a in _format_questions(final):
            lines += [f"- [ ] {_markdown(q)}"]
            if a:
                lines += [f"  - {t('参考答案')}　{_markdown(a)}"]
    if not chapters:
        lines += ["## " + t("逐字稿"), ""]
        lines += [f"- [{timestamp(s['start'])}] {_markdown(s['text'])}" for s in transcript["segments"]]
    return "\n".join(lines).strip() + "\n"


def _chapter_html(t: Labels, chapters: list[dict]) -> tuple[str, str]:
    nav, sections = [], []
    for i, chapter in enumerate(chapters, 1):
        start, title = chapter["start"], esc(chapter["title"])
        nav.append(
            f'<a class="chapter-link" href="#ch-{i}"><span>{i:02}</span>'
            f"<b>{title}</b><time>{timestamp(start)}</time></a>"
        )
        parts = [f'<section class="chapter" id="ch-{i}"><h3><span>{i:02}</span> {title}</h3>']
        if not chapter["points"]:
            parts.append(_cue(t, start))
        for point, ts, method in chapter["points"]:
            parts.append(f'<div class="point">{_cue(t, ts, method)}<p>{esc(point)}</p></div>')
        if chapter["concepts"]:
            parts.append(
                '<div class="terms">'
                + "".join(f"<span>{esc(x)}</span>" for x in chapter["concepts"])
                + "</div>"
            )
        for name, items in (("本节举例", chapter["examples"]), ("继续思考", chapter["questions"])):
            if items:
                parts.append(f"<details><summary>{t(name)}</summary>{_list(items)}</details>")
        sections.append("".join(parts) + "</section>")
    return "".join(nav), "".join(sections)


def _notes(summary: dict, chapters: list[dict], sections: str) -> str:
    t = Labels(summary.get("output_language"))
    final = summary["final"]
    parts = []
    if final.get("core_purpose") or final.get("overall_summary"):
        parts.append(f'<section class="lead"><div class="kicker">{icon("focus")} {t("本讲要点")}</div>')
        if final.get("core_purpose"):
            parts.append(f"<h2>{esc(final['core_purpose'])}</h2>")
        if final.get("overall_summary"):
            parts.append(f"<p>{esc(final['overall_summary'])}</p>")
        parts.append("</section>")
    if final.get("key_concepts"):
        parts.append(f'<h2 class="heading">{icon("layers")}{t("关键概念")}</h2><dl>')
        for term, desc in _format_concepts(final):
            parts.append(f"<div><dt>{esc(term)}</dt><dd>{esc(desc)}</dd></div>")
        parts.append("</dl>")
    if (
        summary["mode"] == "legacy"
        and chapters
        and summary.get("section_notes")
        and final.get("chapter_outline")
    ):
        outline = [
            f"{c.get('ts', '')}　{c.get('title', '')}　{c.get('abstract', '')}"
            for c in final["chapter_outline"]
            if isinstance(c, dict)
        ]
        parts.append(f"<details><summary>{t('原章节大纲')}</summary>{_list(outline)}</details>")
    if sections:
        title = "原文摘录" if summary["mode"] == "extractive" else "章节笔记"
        parts.append(f'<h2 class="heading">{icon("note")}{t(title)}</h2>')
        parts.append(f'<p class="hint">{t("点击时间定位原文。≈ 表示近似位置，请结合上下文核对。")}</p>')
        parts.append(sections)
    for name, field in (("课堂例子", "key_examples"), ("补充", "notes_to_lecturer")):
        if final.get(field):
            parts.append(f'<h2 class="heading">{icon("layers")}{t(name)}</h2>{_list(final[field])}')
    return "".join(parts)


def _questions(t: Labels, final: dict) -> str:
    questions = _format_questions(final)
    if not questions:
        return ""
    parts = [
        '<div class="mastery"><b id="progress"></b><progress value="0" max="'
        + str(len(questions))
        + f'" aria-label="{t("自测掌握进度")}"></progress></div>'
    ]
    for i, (question, answer) in enumerate(questions, 1):
        parts.append(f'<article class="quiz-card"><h3><span>{i:02}</span>{esc(question)}</h3>')
        if answer:
            parts.append(f"<details><summary>{t('查看参考答案')}</summary><p>{esc(answer)}</p>")
            raw = final["self_check_questions"][i - 1]
            if isinstance(raw, dict) and raw.get("quote") and "start" in raw:
                parts.append(
                    f'<div class="point">{_cue(t, seconds(raw["start"]), "literal")}'
                    f"<p>{esc(raw['quote'])}</p></div>"
                )
            parts.append("</details>")
        parts.append(f'<label><input type="checkbox" data-card="{i}"> {t("我已掌握")}</label></article>')
    return "".join(parts)


def _player(t: Labels, directory: Path, transcript: dict) -> str:
    audio = transcript.get("audio_path")
    if audio not in ("audio.opus", "audio.wav"):
        audio = next((n for n in ("audio.opus", "audio.wav") if (directory / n).is_file()), None)
    if not audio or not (directory / audio).is_file():
        return ""
    return (
        f'<div class="player"><audio controls preload="metadata" src="{audio}" aria-label="{t("课程音轨")}"></audio>'
        f'<label><input type="checkbox" id="follow" checked> {t("跟读")}</label>'
        f'<select id="speed" aria-label="{t("播放速度")}">'
        + "".join(
            f'<option value="{n}" {"selected" if n == 1 else ""}>{n}×</option>'
            for n in (0.75, 1, 1.25, 1.5, 1.75, 2)
        )
        + "</select></div>"
    )


def render_html(
    summary_json_path: Path, transcript_json_path: Path, output_path: Path, meta: dict | None = None
) -> Path:
    summary, transcript = read_json(Path(summary_json_path)), load_transcript(Path(transcript_json_path))
    if (
        not isinstance(summary, dict)
        or not isinstance(summary.get("final"), dict)
        or "_error" in summary["final"]
    ):
        raise DigestError("无有效总结。请先用 --resume 重新生成笔记。")
    expected = fingerprint([transcript["segments"], transcript["duration"]])
    if summary.get("transcript_id") and summary["transcript_id"] != expected:
        raise DigestError("笔记与转写内容不匹配。请用 --resume 重新生成笔记。")
    t = Labels(summary.get("output_language"))
    mode = summary.get("mode") or "legacy"
    meta = meta or summary.get("meta") or {}
    summary.update(meta=meta, mode=mode)
    title = meta.get("sub_title") or t("课堂笔记")
    course = meta.get("course_title") or ""
    context = "　/　".join(
        str(item) for item in (meta.get("course_code"), course, meta.get("term_name")) if item
    )
    duration = transcript["duration"]
    segments = transcript["segments"]
    details = [timestamp(duration), t.segments(len(segments))]
    if meta.get("lecturer_name"):
        details.append(meta["lecturer_name"])
    try:
        if meta.get("start_at"):
            details.append(datetime.fromtimestamp(int(meta["start_at"])).strftime("%Y.%m.%d"))
    except (ValueError, TypeError, OSError, OverflowError):
        pass
    chapters = _chapters(summary, duration)
    nav, sections = _chapter_html(t, chapters)
    notes = _notes(summary, chapters, sections)
    quiz = _questions(t, summary["final"])
    tabs = []
    for name, label, count, visible in (
        ("notes", "笔记", 0, notes),
        ("text", "逐字稿", len(segments), True),
        ("quiz", "自测", len(_format_questions(summary["final"])), quiz),
    ):
        if visible:
            badge = f"<span>{count}</span>" if count else ""
            tabs.append(
                f'<button type="button" data-tab="{name}" aria-controls="{name}">{t(label)}{badge}</button>'
            )
    source = _source_url(meta)
    backlink = (
        f'<a class="source" href="{esc(source)}" target="_blank" rel="noreferrer noopener">'
        f"{t('回到课程')} {icon('external')}</a>"
        if source
        else ""
    )
    lines = [
        f'<div class="segment" data-start="{s["start"]}" data-end="{s["end"]}" id="seg-{s["i"]}">'
        f"{_cue(t, s['start'], 'literal')}<p>{esc(s['text'])}</p></div>"
        for s in segments
    ]
    body_md = markdown(summary, transcript, chapters)
    directory = Path(output_path).parent
    engine = (summary.get("generation") or {}).get("model") or ""
    footer = " · ".join(
        esc(s)
        for s in (
            f"Pipeline Digest {__version__}",
            t("字幕")
            if transcript.get("model") == "字幕" and transcript.get("device") == "import"
            else transcript.get("model"),
            transcript.get("device"),
            engine,
        )
        if s
    )
    html_text = Template(_asset("report.html")).substitute(
        lang=t.lang,
        menu_label=t("打开章节目录"),
        back_top=t("回到顶部"),
        search_label=t("查找原文"),
        print_label=t("打印或另存为 PDF"),
        theme_label=t("切换明暗主题"),
        chapter_label=t("章节目录"),
        export_label=t("导出 Markdown"),
        tabs_label=t("切换复习视图"),
        reset_label=t("清除搜索"),
        return_label=t("返回匹配项"),
        saved_label=t("收藏"),
        pin_label=t("收藏原句"),
        remove_label=t("移除收藏"),
        sheet_label=t("导出复习单"),
        empty_saved=t("在逐字稿中点击书签，即可把原句和时间存到这里。"),
        storage_hint=t("收藏保存在当前浏览器，请导出复习单以便留存。"),
        no_storage=t("浏览器存储不可用，关闭前请导出复习单。"),
        transcript_key=expected[:20],
        title=esc(title),
        context=esc(context),
        meta=" · ".join(map(esc, details)),
        css=_asset("report.css"),
        js=_asset("report.js"),
        icons=_asset("icons.svg"),
        mode=esc(t(MODES.get(mode, "笔记"))),
        nav=nav,
        source=backlink,
        tabs="".join(tabs),
        count=len(chapters),
        notes=notes,
        quiz=quiz,
        transcript="".join(lines),
        footer=footer,
        player=_player(t, directory, transcript),
        md=esc(body_md),
        key=report_key(expected, summary["final"]),
        notice=t(
            "内容为虚构教学示例，逐字稿仅展示节选。"
            if mode == "demo"
            else "AI 笔记和参考答案可能有误，请对照原文核实。"
            if mode in ("ai", "local", "legacy")
            else "根据原文自动选句，未调用大语言模型。"
            if mode == "extractive"
            else "本页仅含转写与检索。"
        ),
    )
    write_text(Path(output_path).with_suffix(".md"), body_md)
    write_text(Path(output_path), html_text)
    return Path(output_path)


if __name__ == "__main__":
    render_html(*[Path(arg) for arg in sys.argv[1:4]])
