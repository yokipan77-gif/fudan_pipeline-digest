"""Batch execution, durable machine-readable status and offline course overview."""

from __future__ import annotations

import html
from pathlib import Path
from string import Template
from urllib.parse import quote

from .common import DigestError, cached, log, public_error, timestamp, write_json, write_text
from .jobs import Runner, Source, job_lock
from .labels import Labels


def _index(root: Path, rows: list[dict], language: str = "zh") -> None:
    t = Labels(language)
    complete = sum(r["status"] == "ok" for r in rows)
    failed = sum(r["status"] == "failed" for r in rows)
    totals = {"completed": complete, "failed": failed, "pending": len(rows) - complete - failed}
    write_json(root / "batch.json", {**totals, "items": rows})
    items = []
    for i, row in enumerate(rows, 1):
        title = html.escape(row["title"])
        if row["status"] == "ok":
            detail = html.escape(row["description"])
            line = (
                f'<a href="{quote(row["report"])}">{title} ↗</a>'
                f"<time>{row['duration']}</time><p>{detail}</p>"
            )
        elif row["status"] == "failed":
            line = f'<b>{title}</b><p class="bad">{html.escape(row["error"])}</p>'
        else:
            line = f"<b>{title}</b><p>{t('待处理')}</p>"
        items.append(f"<article><span>{i:02}</span><div>{line}</div></article>")
    page = Template("""<!doctype html><html lang="$lang"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'">
<title>$heading · Pipeline Digest</title>
<style>
*{box-sizing:border-box}
body{font:16px/1.75 system-ui,"Microsoft YaHei",sans-serif;color:#192d28;max-width:850px;
margin:44px auto;padding:0 24px;background:#fcfcfa;overflow-wrap:anywhere}
h1{margin:.2em 0;font-size:32px}strong,a{color:#006b58}
article{padding:22px 0;border-bottom:1px solid #e0e6e1;display:grid;grid-template-columns:40px 1fr}
span,time{font:14px/2 monospace;color:#5c6863}time{padding-left:14px}
a{font-weight:650;text-decoration:none}a:hover{text-decoration:underline}
p{margin:6px 0 0;font-size:14px;color:#52615c}p.bad{color:#af392a}
input{width:100%;padding:12px 16px;margin:22px 0 10px;border:1px solid #c9d8d1;border-radius:10px;font:inherit}
[hidden]{display:none}
</style><body><strong>Pipeline Digest</strong><h1>$heading</h1>""").substitute(
        lang=t.lang, heading=t("课程索引")
    )
    page += (
        f"<p>{t.lessons(len(rows))} · {t('已完成')} {complete} · {t('失败')} {failed} · "
        f"{t('待处理')} {totals['pending']}</p>"
    )
    page += (
        f'<input type="search" placeholder="{t("查找标题、章节或概念")}" aria-label="{t("查找课程")}">'
        + "".join(items)
    )
    page += """<script>
document.querySelector('input').oninput = e => {
  const q = e.target.value.trim().toLowerCase();
  document.querySelectorAll('article').forEach(a => {a.hidden = !a.textContent.toLowerCase().includes(q);});
};
</script></body></html>"""
    write_text(root / "index.html", page)


def run_batch(runner: Runner, root: Path, jobs: list[tuple[Source, str]]) -> tuple[Path, int]:
    if not jobs:
        raise DigestError("本次没有可处理的文件或可播放的录像。")
    rows = [
        {"title": title, "id": source.sub or source.uid[:10], "status": "pending"}
        for source, title in jobs
    ]
    with job_lock(root):
        _index(root, rows, runner.cfg["output_language"])
        for i, ((source, _), row) in enumerate(zip(jobs, rows, strict=True), 1):
            log(f"\n[批量] {i}/{len(jobs)}")
            try:
                path = runner.run(source, root)
                summary = cached(path.parent / "summary.json")
                transcript = cached(path.parent / "transcript.json")
                final = summary["final"]
                keywords = [
                    str(c.get("title") or "")
                    for c in final.get("chapter_outline", [])
                    if isinstance(c, dict)
                ]
                keywords += [
                    str(c.get("term") or "") if isinstance(c, dict) else str(c)
                    for c in final.get("key_concepts", [])
                ]
                row.update(
                    status="ok",
                    report=path.relative_to(root).as_posix(),
                    title=str(summary["meta"].get("sub_title") or row["title"]),
                    duration=timestamp(transcript["duration"]),
                    description=" · ".join(keywords),
                )
            except Exception as exc:
                row.update(status="failed", error=public_error(exc))
                log(f"[批量] 第 {i} 节失败，{row['error']}")
            _index(root, rows, runner.cfg["output_language"])
    failed = sum(row["status"] == "failed" for row in rows)
    log(f"[批量] 成功 {len(rows) - failed}，失败 {failed}。详情见 batch.json。")
    if len(rows) > failed:
        log(f'[检索] 在本机查找各节原文可用 --library "{root}"。索引将包含逐字稿全文。')
    return root / "index.html", failed
