"""Configuration is read-only. Relative paths belong to the config file."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .common import DigestError

DEFAULTS: dict[str, Any] = {
    "mode": "extractive",
    "output_dir": "./output",
    "cache_dir": "./cache",
    "ffmpeg_path": "auto",
    "whisper_model": "large-v3",
    "whisper_device": "auto",
    "whisper_compute_type": "auto",
    "whisper_batch_size": 8,
    "whisper_language": "zh",
    "output_language": "zh",
    "whisper_hotwords": "",
    "word_timestamps": False,
    "whisper_block_seconds": 600,
    "local_files_only": False,
    "deepseek_base_url": "https://api.deepseek.com",
    "deepseek_summary_model": "deepseek-flash",
    "local_base_url": "http://127.0.0.1:11434/v1",
    "local_model": "qwen3:4b",
    "json_mode": True,
    "window_seconds": 480,
    "chunk_chars": 4800,
    "reduce_chars": 12000,
    "summary_workers": 1,
    "api_attempts": 3,
    "deepseek_read_timeout": 300,
    "browser": "chrome",
    "login_timeout": 180,
    "tenant_code": "222",
}

RANGES = {
    "whisper_batch_size": (1, 128),
    "whisper_block_seconds": (30, 3600),
    "window_seconds": (10, 3600),
    "chunk_chars": (256, 64000),
    "reduce_chars": (2048, 256000),
    "summary_workers": (1, 8),
    "api_attempts": (1, 8),
    "deepseek_read_timeout": (1, 3600),
    "login_timeout": (10, 1800),
    "cdp_port": (1, 65535),
}


class Config:
    def __init__(self, data: dict[str, Any] | None = None, *, root: Path | None = None) -> None:
        self.root = (root or Path.cwd()).resolve()
        self._data = {**DEFAULTS, **(data or {})}
        for name, (low, high) in RANGES.items():
            if name in self._data:
                value = self[name]
                if type(value) is not int or not low <= value <= high:
                    raise DigestError(f"{name} 必须是 {low} 到 {high} 之间的整数。")
        for name, options in {
            "mode": ("extractive", "local", "ai", "transcript"),
            "output_language": ("zh", "en"),
            "whisper_device": ("cuda", "cpu", "auto"),
            "browser": ("chrome", "msedge", "chromium"),
        }.items():
            if self[name] not in options:
                raise DigestError(f"{name} 请选择 {' / '.join(options)}。")
        for name, default in DEFAULTS.items():
            if name == "whisper_hotwords":
                if not isinstance(self[name], str) or len(self[name]) > 400:
                    raise DigestError("课程术语提示必须是 400 字以内的字符串。")
            elif isinstance(default, str) and (
                not isinstance(self[name], str) or not self[name].strip()
            ):
                raise DigestError(f"{name} 必须是非空字符串。")
            if isinstance(default, bool) and not isinstance(self[name], bool):
                raise DigestError(f"{name} 必须是 true 或 false。")

    def __getitem__(self, name: str) -> Any:
        return self._data[name]

    def get(self, name: str, default: Any = None) -> Any:
        return self._data.get(name, default)

    def override(self, **changes) -> Config:
        changes = {k: v for k, v in changes.items() if v is not None}
        return Config({**self._data, **changes}, root=self.root)

    def path(self, value: str) -> Path:
        return (self.root / Path(value).expanduser()).resolve()

    @property
    def output_dir(self) -> Path:
        return self.path(self["output_dir"])

    @property
    def cache_dir(self) -> Path:
        return self.path(self["cache_dir"])

    @property
    def model(self) -> str:
        return self["local_model"] if self["mode"] == "local" else self["deepseek_summary_model"]

    @property
    def endpoint(self) -> str:
        local = self["mode"] == "local"
        url = self["local_base_url" if local else "deepseek_base_url"].strip().rstrip("/")
        try:
            parts = urlsplit(url)
            invalid = not parts.hostname or parts.port == 0 or parts.username is not None
        except ValueError:
            raise DigestError("请检查模型服务地址和端口。") from None
        if invalid or parts.query or parts.fragment or "\\" in url or any(c.isspace() for c in url):
            raise DigestError("模型地址不能带账号、空白、查询参数或片段。")
        if local:
            if parts.scheme not in ("http", "https") or parts.hostname not in (
                "127.0.0.1",
                "::1",
                "localhost",
            ):
                raise DigestError("local 模式只连接本机，请检查 local_base_url。")
        elif parts.scheme != "https":
            raise DigestError("云端模型需要 HTTPS，本机服务请使用 --mode local。")
        return url

    @property
    def api_key(self) -> str:
        # Never forward a DeepSeek environment credential to another provider.
        if self["mode"] == "local":
            return os.getenv("DIGEST_LOCAL_API_KEY", "")
        if urlsplit(self.endpoint).hostname == "api.deepseek.com":
            value = os.getenv("DEEPSEEK_API_KEY") or self.get("deepseek_api_key")
            hint = "DEEPSEEK_API_KEY"
        else:
            value = os.getenv("DIGEST_API_KEY") or self.get("api_key")
            hint = "DIGEST_API_KEY"
        if (
            not isinstance(value, str)
            or not value.strip()
            or value.strip() in ("sk-...", "YOUR_API_KEY")
        ):
            raise DigestError(f"AI 总结需要设置 {hint}。不联网可选 --mode extractive。")
        return value.strip()


def load_config(path: Path | None = None) -> Config:
    if path is None:
        path = Path.cwd() / "config.json"
        if not path.is_file():
            return Config()
    path = Path(path).expanduser().resolve()
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise DigestError(f"配置文件第 {exc.lineno} 行、第 {exc.colno} 列不是有效 JSON。") from exc
    except (OSError, UnicodeError) as exc:
        raise DigestError("无法读取配置文件，请检查 --config 和文件编码。") from exc
    if not isinstance(data, dict):
        raise DigestError("配置文件须为 JSON 对象。")
    return Config(data, root=path.parent)
