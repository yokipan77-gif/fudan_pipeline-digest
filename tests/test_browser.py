"""No network or login. Install Chromium with playwright install chromium for these tests."""

import hashlib
import json
from pathlib import Path

import pytest

from src import icourse_api
from src.common import DigestError
from src.config import Config
from src.jobs import demo

sync_api = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as pw:
        if not Path(pw.chromium.executable_path).exists():
            pytest.skip("Chromium is not installed")
        instance = pw.chromium.launch()
        yield instance
        instance.close()


@pytest.fixture
def page(browser):
    p = browser.new_page()
    p.set_default_timeout(4000)
    yield p
    p.close()


@pytest.mark.parametrize("width", [360, 768, 1440])
def test_offline_notebook(page, tmp_path, width):
    report = demo(tmp_path)
    page.set_viewport_size({"width": width, "height": 800})
    calls, errors = [], []
    page.on("request", lambda r: calls.append(r.url) if r.url.startswith(("https:", "http:")) else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(report.as_uri())
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    assert page.locator("#notes").is_visible()
    assert page.locator("#text").is_hidden()
    page.keyboard.press("/")
    page.keyboard.type("[.*$!")
    page.locator("#results").filter(has_text="没有").wait_for()
    page.locator("#search").fill("权重")
    page.locator("mark").first.wait_for()
    assert page.locator(".segment:visible").count() == 4
    page.keyboard.press("Escape")
    if width <= 900:
        page.locator("#menu").click()
    page.locator(".chapter-link").nth(1).click()
    page.locator("#ch-2 .cue").first.click()
    assert page.locator(".segment.current").get_attribute("data-start") == "174.0"
    page.locator('[data-tab="quiz"]').click()
    page.locator(".quiz-card summary").first.click()
    page.locator("[data-card]").first.check()
    assert "1 / 3" in page.locator("#progress").inner_text()
    page.locator("#theme").click()
    theme = page.locator("html").get_attribute("data-theme")
    page.reload()
    assert theme == page.locator("html").get_attribute("data-theme")
    assert page.locator("[data-card]").first.is_checked()
    if width <= 900:
        page.locator("#menu").click()
    with page.expect_download() as info:
        page.locator("#download").click()
    assert info.value.path().read_bytes() == report.with_suffix(".md").read_bytes()
    assert not calls and not errors


def test_browser_lesson_and_stream(page, tmp_path):
    # More than two chunks, plus a non-aligned tail. No video file is checked into Git.
    content = bytes(range(256)) * 9000 + b"tail"
    url = "https://media.example.test/mock.mp4?private=SIGNED_TEST_ONLY"
    attempts = 0
    pages = []
    requests = []

    def serve(route):
        nonlocal attempts
        req = route.request
        requests.append(req.url)
        if req.url == url:
            if req.resource_type == "media":
                return route.abort()
            attempts += 1
            if attempts == 1:
                return route.fulfill(
                    status=403, headers={"Access-Control-Allow-Origin": icourse_api.BASE}
                )
            return route.fulfill(
                content_type="video/mp4",
                body=content,
                headers={"Access-Control-Allow-Origin": icourse_api.BASE},
            )
        if req.url.startswith(icourse_api.BASE + "/courseapi/"):
            data = {"data": {"course_id": "12", "sub_id": 34, "sub_title": "虚构内容"}}
            if "get-course-detail" in req.url:
                data = {"data": {"title": "测试课程"}}
            if "catalogue" in req.url:
                data = {"result": {"data": [{"status": 6, "sub_id": 34, "title": "第 1 讲"}]}}
            return route.fulfill(content_type="application/json", body=json.dumps(data))
        if req.url.startswith(icourse_api.BASE + "/"):
            pages.append(req.url)
            return route.fulfill(
                content_type="text/html", body=f'<video preload="none" src="{url}"></video>'
            )
        return route.abort()

    page.route("**/*", serve)
    client = icourse_api.ICourse(page, Config())
    assert client.catalogue("12")[0]["sub_id"] == "34"
    meta = client.metadata("12", "34")
    assert (meta["course_title"], meta["sub_title"]) == ("测试课程", "虚构内容")
    assert "SIGNED_TEST_ONLY" not in str(meta)
    assert not client._same_lesson("1", "3")
    target = tmp_path / "test.mp4"
    client.download("12", "34", target)
    assert attempts == 2
    assert hashlib.sha256(target.read_bytes()).digest() == hashlib.sha256(content).digest()
    assert not (tmp_path / "cookies").exists()
    assert len([u for u in pages if "/livingroom" in u]) == 2
    assert all(u.startswith(icourse_api.BASE + "/") or u == url for u in requests)


def test_reject_changed_lesson(page, tmp_path):
    page.route(
        "**/*",
        lambda r: r.fulfill(
            content_type="text/html", body='<video src="https://example.test/a"></video>'
        ),
    )
    page.goto(icourse_api.livingroom_url("112", "34", "222"))
    client = icourse_api.ICourse(page, Config())
    with pytest.raises(DigestError, match="改变"):
        client._stream("12", "34", tmp_path / "video.mp4")


def test_login_redirect_with_mock_browser(page):
    def route(r):
        if "/login?" in r.request.url:
            return r.fulfill(
                content_type="text/html", body='<a href="https://icourse.fudan.edu.cn/home">登录</a>'
            )
        if "/livingroom?" in r.request.url:
            return r.fulfill(
                content_type="text/html",
                body='<script>location.replace("https://login.example.test/login?next=ok")</script>',
            )
        if "/home" in r.request.url:
            return r.fulfill(content_type="text/html", body="welcome")
        if "/courseapi/" in r.request.url:
            if not r.request.headers.get("referer", "").endswith("/home"):
                return r.fulfill(status=401)
            return r.fulfill(json={"data": {"sub_id": "3", "sub_title": "Test"}})
        return r.abort()

    page.route("**/*", route)
    page.add_init_script("""if (location.hostname === 'login.example.test')
      setTimeout(() => document.querySelector('a').click(), 300)""")
    client = icourse_api.ICourse(page, Config({"login_timeout": 10}))
    assert client.metadata("12", "3")["sub_title"] == "Test"


def test_cross_lesson_search_offline_and_safe(page, tmp_path):
    from src import pipeline
    from src.library import build_library

    errors, network = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: network.append(r.url) if r.url.startswith("http") else None)
    page.set_viewport_size({"width": 360, "height": 740})
    for name in ("第一课 #1", "第二课"):
        source = tmp_path / f"{name}.srt"
        source.write_text(
            "1\n00:00:00,000 --> 00:00:02,000\n开场\n\n"
            "2\n00:00:03,000 --> 00:00:05,000\n权重 </script><script>window.bad=1</script>\n\n",
            encoding="utf-8",
        )
        assert pipeline.main(["--input", str(source), "--output-dir", str(tmp_path)]) == 0
    library, skipped = build_library(tmp_path)
    assert not skipped
    page.goto(library.as_uri())
    page.keyboard.press("/")
    page.locator("input").fill("权重")
    page.locator("mark").first.wait_for()
    assert page.locator(".hit").count() == 2
    assert page.evaluate("document.body.scrollWidth <= innerWidth && !window.bad")
    page.locator("input").fill("unmatched")
    page.locator("#count").filter(has_text="没有").wait_for()
    page.keyboard.press("Escape")
    assert page.locator("article").count() == 2
    page.locator("input").fill("权重")
    page.locator(".hit").first.click()
    page.locator("#seg-1.current").wait_for()
    assert page.locator("#text").is_visible() and page.url.endswith("#seg-1")
    assert page.evaluate("!window.bad")
    assert not network and not errors


@pytest.mark.parametrize("width", [360, 1280])
def test_english_search_context_and_review(page, tmp_path, width):
    from src.library import build_library

    errors, network = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: network.append(r.url) if r.url.startswith("http") else None)
    page.set_viewport_size({"width": width, "height": 800})
    page.goto(demo(tmp_path, "en").as_uri())
    page.keyboard.press("/")
    page.keyboard.type("we")
    page.locator("#seg-3 mark").first.wait_for()
    page.keyboard.type("ights")
    page.locator("#results").filter(has_text="5 matches").wait_for()
    assert not page.locator(".segment[hidden] mark").count()
    visible = page.locator(".segment:visible")
    assert visible.count() == 5
    hit = visible.locator(".cue").filter(has_text="08:32")
    hit.click()
    assert visible.count() == 17
    active = page.locator(".segment.current")
    assert "60%" in active.inner_text() and "50%" in active.inner_text()
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.locator("#return").click()
    assert visible.count() == 5 and hit.evaluate("el => el === document.activeElement")
    assert page.locator("#search").input_value() == "weights"
    page.locator('[data-tab="quiz"]').click()
    card = page.locator(".quiz-card").nth(1)
    card.get_by_text("Show answer").click()
    assert "60%" in card.inner_text()
    card.locator("input").check()
    assert "Mastered 1" in page.locator("#progress").inner_text()
    card.locator(".cue").click()
    assert "08:32" in active.inner_text() and page.locator("#return").is_hidden()
    demo(tmp_path)
    library, skipped = build_library(tmp_path, "en")
    assert not skipped
    page.goto(library.as_uri())
    assert page.locator("article").count() == 2
    page.locator("input").fill("equal weights")
    page.locator(".hit").click()
    active.wait_for()
    assert "08:32" in active.inner_text()
    assert not errors and not network


@pytest.mark.parametrize(("language", "heading"), [("zh", "课程索引"), ("en", "Course index")])
def test_batch_and_playback_follow_in_context(page, tmp_path, language, heading):
    import wave

    from src import pipeline

    (tmp_path / "talk.srt").write_text(
        "1\n00:00:00,000 --> 00:00:02,000\n权重 weights\n\n"
        "2\n00:00:02,000 --> 00:00:10,000\n下一句 next line\n",
        encoding="utf-8",
    )
    assert pipeline.main(["--folder", str(tmp_path), "--output-language", language]) == 0
    [index] = (tmp_path / "output").glob("*/index.html")
    [lesson] = index.parent.glob("*/summary.html")
    # Exercise real browser media events with a short silent track and a deterministic seek.
    with wave.open(str(lesson.with_name("audio.wav")), "wb") as audio:
        audio.setparams((1, 2, 8000, 0, "NONE", ""))
        audio.writeframes(bytes(10 * 8000 * 2))
    assert pipeline.main(["--render", str(lesson.parent)]) == 0
    page.goto(index.as_uri())
    assert page.locator("h1").inner_text() == heading
    page.locator("article a").click()
    page.locator("#search").fill("weights")
    page.locator("mark").wait_for()
    page.locator(".segment:visible .cue").click()
    page.wait_for_function("!document.querySelector('audio').paused")
    page.locator("audio").evaluate("audio => audio.currentTime = 3")
    page.locator("#seg-1.current").wait_for()
    page.locator("#return").click()
    assert page.locator("#seg-0.current").is_visible() and page.locator("#seg-1").is_hidden()


@pytest.mark.parametrize("private", [False, True])
def test_save_export_and_remove_passages(page, tmp_path, private):
    if private:
        page.add_init_script(
            "Object.defineProperty(window, 'localStorage', {get(){throw Error('blocked')}})"
        )
    page.set_viewport_size({"width": 360, "height": 780})
    page.goto(demo(tmp_path, "en").as_uri())
    page.locator("#search").fill("weights")
    page.locator("mark").first.wait_for()
    for i in (13, 8):
        page.locator(f"#seg-{i} .pin").click()
    assert page.locator("#saved-count").inner_text() == "2"
    if not private:
        page.reload()
    page.locator("[data-tab=saved]").click()
    assert page.locator(".saved-row").count() == 2
    assert ("unavailable" in page.locator("#storage-hint").inner_text()) == private
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    with page.expect_download() as download:
        page.locator("#export-saved").click()
    assert download.value.suggested_filename == "review.txt"
    sheet = download.value.path().read_text(encoding="utf-8")
    assert sheet.index("[05:07]") < sheet.index("[08:32]") and "60%" in sheet and "[06:21]" not in sheet
    page.locator(".saved-row .cue").last.click()
    assert "08:32" in page.locator(".current").inner_text()
    page.locator("[data-tab=saved]").click()
    for _ in range(2):
        page.locator(".saved-row .pin").first.click()
    assert page.locator("#empty-saved").is_visible() and page.locator("#export-saved").is_hidden()
    assert page.locator("[data-tab=saved]").evaluate("e => e===document.activeElement")
