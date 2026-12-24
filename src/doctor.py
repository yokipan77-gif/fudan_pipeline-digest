"""Local preflight only. Never query a browser session or send API credentials."""

from __future__ import annotations

import importlib.util
import platform
import shutil
import subprocess
from pathlib import Path

from . import __version__
from .common import DigestError, log
from .config import Config
from .download import ffmpeg
from .transcribe import prepare_cuda, resolve_model, select_device


def diagnose(cfg: Config) -> int:
    log(f"Pipeline Digest {__version__} · Python {platform.python_version()} · {platform.system()}")
    log("[✓] 演示、字幕导入和离线复习页只依赖 Python。")
    log(f"[目录] {cfg.output_dir}")
    path = cfg.output_dir
    while not path.exists() and path != path.parent:
        path = path.parent
    log(f"[磁盘] 可用 {shutil.disk_usage(path).free / 2**30:.1f} GiB")
    errors = 0
    try:
        exe = ffmpeg(cfg)
        version = (
            subprocess.check_output(
                [exe, "-version"],
                timeout=8,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            .decode(errors="replace")
            .splitlines()[0]
        )
        log(f"[音轨] {version.split(' Copyright')[0]}\n       {exe}")
        default = shutil.which("ffmpeg")
        if default and Path(default) != Path(exe):
            log("[提示] PATH 中另有 FFmpeg，转码将使用上面列出的版本。")
    except (OSError, DigestError, subprocess.SubprocessError, IndexError):
        log("[可选] 找不到可用 FFmpeg，处理音视频需安装 .[asr]。")
    if importlib.util.find_spec("faster_whisper"):
        prepare_cuda()
        try:
            import ctranslate2
            import faster_whisper

            count = ctranslate2.get_cuda_device_count()
            log(
                f"[转写] faster-whisper {faster_whisper.__version__} · CTranslate2 {ctranslate2.__version__}"
                f" · 可见 CUDA 设备 {count} 台"
            )
            try:
                device = select_device(cfg["whisper_device"], count)
                log(f"[设备] 预计使用 {device}")
            except DigestError as exc:
                errors += 1
                log(f"[!] {exc}")
            model = resolve_model(cfg)
            if Path(model).is_dir():
                log(f"[模型] 本地目录 {Path(model).name}")
            else:
                log(
                    f"[模型] {model} · 启动时检查缓存"
                    + ("，仅限本机。" if cfg["local_files_only"] else "，缺失时下载。")
                )
            log("[提示] 设备枚举不等于实际推理，建议先用短音频试跑。")
        except (RuntimeError, ImportError, OSError, DigestError):
            log("[!] 语音依赖或本地模型无法加载，请核对安装和模型目录。")
            errors += 1
    else:
        if cfg["whisper_device"] == "cuda":
            errors += 1
            log("[!] 未安装语音依赖，无法检测指定的 CUDA 设备，请安装 .[asr]。")
        else:
            log("[可选] 未安装语音依赖，转写文件需要 .[asr]。")
    if importlib.util.find_spec("playwright"):
        log(f"[icourse] 已安装 Playwright · 浏览器 {cfg['browser']}（未启动）")
    else:
        log("[可选] 使用 icourse 时请安装 .[browser]。")
    if cfg["mode"] in ("ai", "local"):
        try:
            _ = cfg.endpoint, cfg.api_key
            log(f"[总结] {cfg['mode']} · {cfg.model} · 已检查配置，未调用模型服务。")
        except DigestError as exc:
            errors += 1
            log(f"[!] {exc}")
    else:
        log(f"[总结] {cfg['mode']} · 不向模型服务发送内容。")
    if cfg.get("cdp_proxy_url") or cfg.get("chrome_user_data_dir"):
        log("[迁移] 旧 CDP 代理和浏览器目录字段已忽略。默认打开独立登录窗口。")
    return int(bool(errors))
