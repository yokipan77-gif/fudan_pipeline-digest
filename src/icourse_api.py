"""Fudan icourse adapter. Login and media URLs stay inside a dedicated browser page."""

from __future__ import annotations

import base64
import re
import time
from contextlib import contextmanager, suppress
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from .common import DigestError, log
from .config import Config
from .download import write_media

BASE = "https://icourse.fudan.edu.cn"
_ENDPOINTS = {
    "lesson": "/courseapi/v3/portal-home-setting/get-sub-info",
    "course": "/courseapi/v3/multi-search/get-course-detail",
    "catalogue": "/courseapi/v2/course/catalogue",
}


def identifier(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", value):
        raise DigestError("课程、节次或租户 ID 格式无效。请从 icourse 录像页复制链接。")
    return value


def parse_livingroom_url(url: str, tenant: str = "222") -> dict[str, str]:
    try:
        parts = urlsplit(url)
        valid = (
            parts.scheme == "https"
            and parts.netloc.lower() in ("icourse.fudan.edu.cn", "icourse.fudan.edu.cn:443")
            and parts.path.rstrip("/") == "/livingroom"
        )
        params = parse_qs(parts.query, keep_blank_values=True, max_num_fields=64)
    except ValueError:
        valid = False
    if not valid:
        raise DigestError("请使用 icourse.fudan.edu.cn 的 HTTPS livingroom 链接。普通媒体直链用 --url。")
    result = {}
    for field in ("course_id", "sub_id", "tenant_code"):
        values = params.get(field, [tenant] if field == "tenant_code" else [])
        if len(values) != 1:
            raise DigestError(f"录像链接应包含唯一的 {field}。")
        result[field] = identifier(values[0])
    return result


def livingroom_url(course: str, sub: str, tenant: str) -> str:
    args = {
        "course_id": identifier(course),
        "sub_id": identifier(sub),
        "tenant_code": identifier(tenant),
    }
    return f"{BASE}/livingroom?{urlencode(args)}"


def catalogue_items(body: dict) -> list[dict]:
    result = body.get("result")
    rows = result.get("data") if isinstance(result, dict) else None
    rows = rows or body.get("data") or []
    if not isinstance(rows, list):
        raise DigestError("课程目录格式已变化，请尝试单节链接。")
    seen, items = set(), []
    for row in rows:
        if not isinstance(row, dict) or row.get("sub_id") is None:
            continue
        sub = identifier(str(row["sub_id"]))
        if sub not in seen:
            seen.add(sub)
            items.append(
                {
                    "sub_id": sub,
                    "title": str(row.get("title") or row.get("sub_title") or sub),
                    "status": str(row.get("status", row.get("sub_status", ""))),
                }
            )
    return items


# Evaluate constant programs on the exact icourse origin only. No browser-wide
# cookie APIs, storage reads, raw JS console or handling of login credentials.
_FETCH_JSON = """
async ({origin, path}) => {
  if (location.origin !== origin) return null;
  const r = await fetch(path, {credentials: 'same-origin', redirect: 'error',
    headers: {'X-Requested-With':'XMLHttpRequest','Accept':'application/json'},
    signal: AbortSignal.timeout(20000)});
  return r.ok ? await r.json() : null;
}
"""

_OPEN_MEDIA = """
async ({origin, course, sub, tenant}) => {
  const params = new URLSearchParams(location.search);
  if (location.origin !== origin || location.pathname.replace(/\\/$/,'') !== '/livingroom'
      || params.get('course_id') !== course || params.get('sub_id') !== sub
      || (params.get('tenant_code') || '222') !== tenant) return {status: 0};
  const url = [...document.querySelectorAll('video')]
    .flatMap(v => [v.currentSrc, v.src]).find(s => s && s.startsWith('https://'));
  if (!url) return {status: 0};
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 60000);
  try {
    const response = await fetch(url, {credentials:'same-origin', cache:'no-store',
      signal:controller.signal, referrerPolicy:'strict-origin-when-cross-origin'});
    if (response.status !== 200 || !response.body || !response.url.startsWith('https://')
        || /^(text\\/|application\\/(json|xml|vnd.apple.mpegurl))/i.test(response.headers.get('Content-Type') || '')) {
      controller.abort();
      return {status: -1};
    }
    return {status: 200, length: response.headers.get('Content-Encoding') ? 0 :
        Number(response.headers.get('Content-Length')) || 0, reader: response.body.getReader(), controller};
  } finally { clearTimeout(timeout); }
}
"""

_READ_MEDIA = """
async stream => {
  const timeout = setTimeout(() => stream.controller.abort(), 90000);
  try {
    const blocks = [];
    let length = 0;
    while (length < 1024 * 1024) {
      const {value, done} = await stream.reader.read();
      if (done) break;
      blocks.push(value);
      length += value.byteLength;
    }
    if (!length) return null;
    const blob = new Blob(blocks);
    return await new Promise((resolve, reject) => {
      const f = new FileReader();
      f.onload = () => resolve(f.result.split(',')[1]);
      f.onerror = () => reject(new Error('read failed'));
      f.readAsDataURL(blob);
    });
  } finally { clearTimeout(timeout); }
}
"""


class ICourse:
    def __init__(self, page, cfg: Config):
        self.page = page
        self.cfg = cfg
        self.tenant = identifier(cfg["tenant_code"])
        self._courses: dict[str, dict] = {}

    def _open(self, url: str, endpoint: str, params: dict) -> dict:
        log("[icourse] 请在专用窗口中完成登录，确认可以访问所选课程。")
        try:
            self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
        except Exception:
            raise DigestError("打不开课程页，请检查校园网或 VPN 连接。") from None
        deadline = time.monotonic() + self.cfg["login_timeout"]
        next_attempt = 0.0
        while time.monotonic() < deadline and not self.page.is_closed():
            if self.page.url.startswith(BASE + "/") and time.monotonic() >= next_attempt:
                next_attempt = time.monotonic() + 3
                data = self._query(endpoint, params)
                if data:
                    return data
            # Yield to Playwright while the user completes SSO in the window.
            self.page.wait_for_timeout(500)
        raise DigestError("登录超时或没有课程数据。请确认账号权限、校园网与课程 ID。")

    def _query(self, endpoint: str, params: dict) -> dict:
        path = _ENDPOINTS[endpoint] + "?" + urlencode(params)
        try:
            body = self.page.evaluate(_FETCH_JSON, {"origin": BASE, "path": path})
        except Exception:
            return {}
        if not isinstance(body, dict):
            return {}
        if endpoint == "catalogue":
            if isinstance(body.get("data"), list) or (
                isinstance(body.get("result"), dict) and isinstance(body["result"].get("data"), list)
            ):
                return body
            return {}
        data = body.get("data")
        return data if isinstance(data, dict) else {}

    def catalogue(self, course: str) -> list[dict]:
        args = {"course_id": identifier(course), "tenant_code": self.tenant}
        body = self._open(f"{BASE}/coursedetail?{urlencode(args)}", "catalogue", {"course_id": course})
        return catalogue_items(body)

    def metadata(self, course: str, sub: str) -> dict:
        url = livingroom_url(course, sub, self.tenant)
        row = self._open(url, "lesson", {"course_id": course, "sub_id": sub})
        if (
            row.get("course_id") is not None
            and str(row["course_id"]) != course
            or row.get("sub_id") is not None
            and str(row["sub_id"]) != sub
        ):
            raise DigestError("平台返回的课程或节次不匹配，已停止本节。")
        if course not in self._courses:
            self._courses[course] = self._query("course", {"course_id": course})
        detail = self._courses[course]
        return {
            "course_id": course,
            "sub_id": sub,
            "source_url": url,
            "course_title": row.get("course_title") or detail.get("title") or f"课程 {course}",
            "sub_title": row.get("sub_title") or f"第 {sub} 节",
            "course_code": detail.get("course_code"),
            "term_name": detail.get("term_name"),
            "duration": row.get("duration"),
            "start_at": row.get("start_at"),
            "lecturer_name": row.get("lecturer_name"),
        }

    def download(self, course: str, sub: str, path: Path) -> None:
        url = livingroom_url(course, sub, self.tenant)
        log("[icourse] 正在等待播放器。必要时请在专用窗口中点击播放。")
        for attempt in range(2):
            try:
                if not attempt and not self._same_lesson(course, sub):
                    self.metadata(course, sub)
                elif attempt:
                    self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
                self._stream(course, sub, path)
                return
            except OSError:
                raise
            except Exception:
                if not attempt and not self.page.is_closed():
                    log("[icourse] 播放器未就绪或传输中断，重新打开本节再试一次。")
                    continue
                raise DigestError(
                    "无法读取本节媒体。请核对登录、回放状态和网络。"
                    "仅支持播放器提供的 HTTPS 媒体文件，可改用已获准的本地文件。"
                ) from None

    def _same_lesson(self, course: str, sub: str) -> bool:
        try:
            ids = parse_livingroom_url(self.page.url)
        except DigestError:
            return False
        return ids == {"course_id": course, "sub_id": sub, "tenant_code": self.tenant}

    def _stream(self, course: str, sub: str, path: Path) -> None:
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            if self.page.evaluate(
                """() => Array.from(document.querySelectorAll('video'))
                  .some(v => [v.currentSrc, v.src].some(u => u.startsWith('https://')))"""
            ):
                break
            self.page.wait_for_timeout(350)
        else:
            raise DigestError("播放器未就绪。")
        if not self._same_lesson(course, sub):
            raise DigestError("课程页已改变。")
        handle = self.page.evaluate_handle(
            _OPEN_MEDIA,
            {
                "origin": BASE,
                "course": course,
                "sub": sub,
                "tenant": self.tenant,
            },
        )
        try:
            status, length = handle.evaluate("s => [s.status, s.length]")
            if status != 200:
                raise DigestError("未获取到完整媒体。")

            def chunks():
                while True:
                    block = handle.evaluate(_READ_MEDIA)
                    if not block:
                        break
                    yield base64.b64decode(block, validate=True)

            write_media(path, chunks(), length)
        finally:
            with suppress(Exception):
                handle.evaluate("s => s.controller?.abort()")
                handle.dispose()


@contextmanager
def connect(cfg: Config):
    """Create one isolated session per invocation. Only close pages we created."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise DigestError('icourse 模式需要 python -m pip install ".[browser]"。') from None
    with sync_playwright() as pw:
        port = cfg.get("cdp_port")
        page = browser = None
        try:
            try:
                if port:
                    browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=10000)
                    context = browser.contexts[0]
                else:
                    browser = pw.chromium.launch(
                        channel=cfg["browser"], headless=False, args=["--mute-audio"]
                    )
                    context = browser.new_context()
                page = context.new_page()
            except Exception:
                if port:
                    raise DigestError("连不上本机专用浏览器，请检查 --cdp-port 或省略该参数。") from None
                raise DigestError(
                    "浏览器启动失败，请检查 Chrome、尝试 --browser msedge，"
                    "或安装 Playwright Chromium 后指定 --browser chromium。"
                ) from None
            yield ICourse(page, cfg)
        finally:
            if page:
                with suppress(Exception):
                    page.close()
            if browser and not port:
                with suppress(Exception):
                    browser.close()
