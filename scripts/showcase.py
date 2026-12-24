"""Regenerate the public demo and screenshots only from the bundled synthetic course.

Run from the checkout with python -m scripts.showcase [--screenshots].
"""

import argparse
import shutil
import tempfile
from pathlib import Path

from src.config import Config
from src.jobs import Options, Runner, Source
from src.render_html import render_html

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "src/sample"
SHOWCASE = ROOT / "docs/showcase"
ASSETS = ROOT / "docs/assets"
ENGLISH_SAMPLE = SHOWCASE / "simpsons-paradox.en.json"


def english_report(root: Path) -> Path:
    """Run the English transcript through the same offline mode as the quick start."""
    runner = Runner(Config({"mode": "extractive"}), Options(title="Simpson's paradox"))
    return runner.run(Source.local(ENGLISH_SAMPLE), root)


def screenshots(page_path):
    from playwright.sync_api import sync_playwright

    ASSETS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1320, "height": 840}, color_scheme="light")
        page.goto(page_path.as_uri())
        page.screenshot(path=ASSETS / "readme-hero.png")
        page.locator("#theme").click()
        page.locator("#search").fill("权重")
        page.locator("mark").first.wait_for()
        page.screenshot(path=ASSETS / "readme-search.png")
        page.keyboard.press("Escape")
        page.locator('[data-tab="quiz"]').click()
        page.locator(".quiz-card summary").first.click()
        page.locator('[data-card="1"]').check()
        page.set_viewport_size({"width": 390, "height": 844})
        page.screenshot(path=ASSETS / "readme-quiz.png")
        english_screenshot(browser)
        browser.close()


def english_screenshot(browser):
    page = browser.new_page(
        viewport={"width": 1240, "height": 748}, color_scheme="light", device_scale_factor=2
    )
    page.goto(ENGLISH_SAMPLE.with_suffix(".html").as_uri())
    page.locator("#search").fill("weights")
    page.locator("mark").first.wait_for()
    page.locator(".segment:visible").filter(has_text="60%").locator("button").click()
    page.mouse.move(2, 2)
    page.evaluate("window.scrollTo(0, 0)")
    page.screenshot(path=ASSETS / "readme-en.png")
    page.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--screenshots", action="store_true")
    args = ap.parse_args()
    destination = SHOWCASE / "preview.html"
    render_html(SAMPLE / "summary.json", SAMPLE / "transcript.json", destination)
    render_html(
        SHOWCASE / "qwen3-4b.json",
        SAMPLE / "transcript.json",
        SHOWCASE / "qwen3-4b.html",
        meta={"sub_title": "辛普森悖论", "course_title": "虚构转写节选 · Qwen3 4B 实跑"},
    )
    with tempfile.TemporaryDirectory() as temp:
        shutil.copyfile(english_report(Path(temp)), ENGLISH_SAMPLE.with_suffix(".html"))
    if args.screenshots:
        screenshots(destination)


if __name__ == "__main__":
    main()
