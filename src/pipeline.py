"""Public CLI. Fast offline paths must stay free of third-party imports."""

from __future__ import annotations

import argparse
import sys
import time
import webbrowser
from contextlib import ExitStack
from functools import cache
from pathlib import Path

from . import __version__, icourse_api
from .batch import run_batch
from .common import DigestError, fingerprint, log, public_error, slug
from .config import Config, load_config
from .doctor import diagnose
from .download import MEDIA_EXTENSIONS
from .jobs import Options, Runner, Source, course_root, demo, job_lock, migrate_v1, render
from .library import build_library
from .transcript import SUBTITLES


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="fudan-digest",
        description="复旦课堂与本地音视频 → 带原文定位的离线复习笔记",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""快速体验
  python -m src.pipeline --demo --open
  python -m src.pipeline --input lecture.mp4 --mode local
  python -m src.pipeline --input lesson.srt --mode ai
  python -m src.pipeline --course-id COURSE_ID --list
  python -m src.pipeline --course-id COURSE_ID --all --limit 2

默认仅在本机选取原句。--mode ai 会把转写和笔记发给配置的云端服务。""",
    )
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    ap.add_argument("livingroom_url", nargs="?", help="icourse 的 livingroom 链接")
    entry = ap.add_mutually_exclusive_group()
    entry.add_argument("--demo", action="store_true", help="生成虚构示例，无需依赖、登录或密钥")
    entry.add_argument("--doctor", action="store_true", help="检查本机环境，不发起模型请求")
    entry.add_argument("--input", type=Path, metavar="FILE", help="本地音视频、SRT、VTT 或转写 JSON")
    entry.add_argument("--folder", type=Path, help="批量处理目录内的音视频或字幕，不进入子目录")
    entry.add_argument("--url", metavar="HTTPS", help="获准访问的 HTTPS 媒体直链")
    entry.add_argument("--resume", type=Path, metavar="DIR", help="从已有转写或音轨继续，无需浏览器")
    entry.add_argument("--render", type=Path, metavar="DIR", help="用现有笔记和转写重建 HTML / Markdown")
    entry.add_argument("--migrate", type=Path, metavar="V1_DIR", help="复制并转换单节旧笔记，保留原目录")
    entry.add_argument("--library", type=Path, metavar="DIR", help="在笔记上级目录创建跨课全文检索页")
    entry.add_argument("--course-id", help="课程 ID，搭配 --sub-id、--all 或 --list")
    course = ap.add_mutually_exclusive_group()
    course.add_argument("--sub-id", help="单节 ID")
    course.add_argument("--all", action="store_true", help="整门课的可用录像")
    course.add_argument("--list", action="store_true", help="查看课程目录，不下载")
    ap.add_argument("--limit", type=int, help="批量时仅处理前 N 项")
    ap.add_argument("--tenant-code", help="租户，默认 222")
    ap.add_argument("--browser", choices=["chrome", "msedge", "chromium"], help="专用登录窗口")
    ap.add_argument("--cdp-port", type=int, help="显式使用本机已启动的专用调试浏览器")
    ap.add_argument("--config", type=Path, help="配置文件，默认当前目录 config.json")
    ap.add_argument("--output-dir", type=Path, help="输出根目录")
    ap.add_argument("--title", help="为单个输入设置标题")
    ap.add_argument(
        "--mode",
        choices=["extractive", "transcript", "local", "ai"],
        help="本地摘录 / 仅转写 / 本机模型 / 云端模型",
    )
    ap.add_argument("--llm-model", help="覆盖聊天模型名称")
    ap.add_argument("--workers", type=int, help="并行总结数，默认 1，最多 8")
    ap.add_argument("--device", choices=["auto", "cuda", "cpu"], help="Whisper 推理设备")
    ap.add_argument("--model", help="Whisper 型号或模型目录")
    ap.add_argument("--compute-type", help="Whisper 精度，如 auto、float16、int8")
    ap.add_argument("--batch-size", type=int, help="Whisper 推理批次大小")
    ap.add_argument("--language", help="语音识别语种，如 zh、en 或 auto")
    ap.add_argument(
        "--output-language", choices=("zh", "en"), help="笔记、报告与检索页语言，默认 zh。保留原文。"
    )
    ap.add_argument("--hotwords", help="给本地 Whisper 的术语提示，如「辛普森悖论，加权平均」")
    ap.add_argument(
        "--word-timestamps", action="store_true", default=None, help="用词级对齐细化字幕边界，增加耗时"
    )
    ap.add_argument(
        "--local-files-only", action="store_true", default=None, help="禁止下载 Whisper 模型"
    )
    ap.add_argument("--audio-format", choices=["opus", "wav"], default="opus", help="保留的音轨格式")
    ap.add_argument("--keep-video", action="store_true", help="保留网络输入的原始媒体")
    ap.add_argument(
        "--force-from",
        choices=["download", "transcribe", "summary"],
        help="强制重做指定步骤，下游按内容重新校验",
    )
    ap.add_argument("--open", action="store_true", help="完成后打开复习页或索引")
    for name in ("cookies", "download", "transcribe", "summarize"):
        ap.add_argument("--skip-" + name, action="store_true", help=argparse.SUPPRESS)
    return ap


def parse_args(argv=None) -> argparse.Namespace:
    ap = parser()
    a = ap.parse_args(argv)
    sources = [
        a.livingroom_url,
        a.demo,
        a.doctor,
        a.input,
        a.folder,
        a.url,
        a.resume,
        a.render,
        a.migrate,
        a.library,
        a.course_id,
    ]
    if sum(map(bool, sources)) != 1:
        ap.error("请只选一个输入。第一次使用可运行 --demo --open。")
    if bool(a.course_id) != bool(a.sub_id or a.all or a.list):
        ap.error("--course-id 需要且只能搭配 --sub-id、--all 或 --list 之一。")
    if a.limit is not None and (a.limit < 1 or not (a.all or a.folder)):
        ap.error("--limit 是批量模式专用的正整数。")
    if a.title and (
        a.folder or a.all or a.list or a.resume or a.render or a.demo or a.migrate or a.library
    ):
        ap.error("--title 仅用于单条原始输入。")
    if (a.resume or a.render or a.library) and a.output_dir:
        ap.error("--resume、--render 和 --library 直接处理指定目录，无需 --output-dir。")
    if a.output_language and (a.render or a.migrate or a.skip_summarize):
        ap.error("保留原笔记时不更改语言。请用 --resume DIR --mode MODE --output-language en 重新生成。")
    if a.resume and a.force_from == "download":
        ap.error("续跑模式不会下载，请使用原始输入命令。")
    if a.skip_summarize and a.force_from == "summary":
        ap.error("--skip-summarize 与 --force-from summary 冲突。")
    return a


def configured(a: argparse.Namespace) -> Config:
    # Demo and render must still work next to a broken config or an expired cloud key.
    cfg = Config() if (a.demo or a.render or a.library) and not a.config else load_config(a.config)
    model = a.model
    if model and Path(model).expanduser().is_dir():
        model = str(Path(model).expanduser().resolve())
    mode = a.mode or cfg["mode"]
    return cfg.override(
        mode=mode,
        output_dir=str(a.output_dir.expanduser().resolve()) if a.output_dir else None,
        whisper_device=a.device,
        whisper_model=model,
        whisper_compute_type=a.compute_type,
        whisper_batch_size=a.batch_size,
        whisper_language=a.language,
        output_language=a.output_language,
        whisper_hotwords=a.hotwords,
        word_timestamps=a.word_timestamps,
        summary_workers=a.workers,
        local_files_only=a.local_files_only,
        tenant_code=a.tenant_code,
        browser=a.browser,
        cdp_port=a.cdp_port,
        deepseek_summary_model=a.llm_model if mode == "ai" else None,
        local_model=a.llm_model if mode == "local" else None,
    )


def run(a: argparse.Namespace, cfg: Config) -> tuple[Path | None, int]:
    if a.doctor:
        return None, diagnose(cfg)
    if a.demo:
        return demo(cfg.output_dir, cfg["output_language"]), 0
    if a.library:
        return build_library(a.library, cfg["output_language"])
    if a.render:
        if not a.render.is_dir():
            raise DigestError("找不到笔记目录。")
        with job_lock(a.render):
            return render(a.render.resolve()), 0
    if a.migrate:
        return migrate_v1(a.migrate, cfg.output_dir), 0

    if a.skip_cookies or a.skip_download or a.skip_transcribe:
        log("[迁移] v2 不读取旧 Cookie。默认根据内容校验和复用进度，离线请用 --resume 目录。")
    if not (a.list or a.skip_summarize) and cfg["mode"] in ("ai", "local"):
        _ = cfg.endpoint, cfg.api_key
        if cfg["mode"] == "ai":
            log("[隐私] 云端 AI 将接收转写文本与分段笔记，可能产生费用。")
        else:
            log("[隐私] 仅连接配置的本机模型服务，请自行确认该服务的外发策略。")
    opts = Options(a.audio_format, a.keep_video, a.force_from or "", a.skip_summarize, a.title)
    runner = Runner(cfg, opts)
    if a.resume:
        return runner.resume(a.resume), 0
    if a.input:
        return runner.run(Source.local(a.input), cfg.output_dir), 0
    if a.url:
        return runner.run(Source.direct(a.url), cfg.output_dir), 0
    if a.folder:
        folder = a.folder.expanduser().resolve()
        if not folder.is_dir():
            raise DigestError("输入目录不存在。")
        files = sorted(
            (
                p
                for p in folder.iterdir()
                if p.is_file()
                and not p.is_symlink()
                and p.suffix.lower() in MEDIA_EXTENSIONS | (SUBTITLES - {".json"})
            ),
            key=lambda p: p.name.casefold(),
        )
        jobs = [(Source.local(path), path.name) for path in files[: a.limit]]
        root = cfg.output_dir / f"{slug(folder.name)}-{fingerprint(str(folder))[:10]}"
        return run_batch(runner, root, jobs)

    if a.livingroom_url:
        ids = icourse_api.parse_livingroom_url(a.livingroom_url, cfg["tenant_code"])
        course, sub = ids["course_id"], ids["sub_id"]
        cfg = cfg.override(tenant_code=a.tenant_code or ids["tenant_code"])
    else:
        course, sub = icourse_api.identifier(a.course_id), a.sub_id
    tenant = icourse_api.identifier(cfg["tenant_code"])
    if sub:
        sub = icourse_api.identifier(sub)
    root = course_root(cfg, course)
    with ExitStack() as resources:

        @cache
        def browser():
            return resources.enter_context(icourse_api.connect(cfg))

        runner = Runner(cfg, opts, browser)
        if sub:
            return runner.run(Source.icourse(course, sub, tenant), root), 0
        items = browser().catalogue(course)
        playable = [row for row in items if row["status"] == "6"]
        log(f"[目录] 共 {len(items)} 节，{len(playable)} 节可回放。")
        if a.list:
            for row in items:
                status = "可回放" if row["status"] == "6" else "跳过"
                log(f"{row['sub_id']}\t{status}\t{row['title']}")
            return None, 0
        jobs = [
            (Source.icourse(course, row["sub_id"], tenant), row["title"]) for row in playable[: a.limit]
        ]
        return run_batch(runner, root, jobs)


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = parse_args(argv)
    start = time.monotonic()
    try:
        path, failed = run(args, configured(args))
        if path:
            label = "部分任务失败" if failed else "完成"
            log(f"[{label}] {time.monotonic() - start:.1f} 秒 → {path}")
            if args.open:
                webbrowser.open(path.resolve().as_uri())
        return int(bool(failed))
    except KeyboardInterrupt:
        log("[中断] 进度已保留。重新运行同一命令可继续。")
        return 130
    except Exception as exc:
        print("[错误] " + public_error(exc), file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
