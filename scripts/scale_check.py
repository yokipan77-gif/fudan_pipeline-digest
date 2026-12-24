"""Exercise a synthetic 20-lecture library and a deep link. No external services or model."""

import contextlib
import io
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from src import pipeline
from src.common import read_json, timestamp
from src.library import build_library


def make_captions(folder: Path):
    folder.mkdir()
    sample = read_json(Path(__file__).resolve().parents[1] / "src/sample/transcript.json")["segments"]
    for i in range(1, 21):
        parts = []
        for j in range(1800):
            body = sample[(j + i) % len(sample)]["text"]
            if j == 1756:
                body += f" 本讲总结第{i:02d}例。"
            start = timestamp(4 * j, precision=",")
            end = timestamp(4 * j + 3.8, precision=",")
            parts.append(f"{j + 1}\n{start} --> {end}\n{body}")
        (folder / f"统计与数据 第{i:02d}讲.srt").write_text("\n\n".join(parts) + "\n", encoding="utf-8")


def run(root: Path):
    folder = root / "lectures"
    make_captions(folder)
    settings = root / "example.json"
    settings.write_text("{}", encoding="utf-8")
    args = ["--folder", str(folder), "--config", str(settings), "--mode", "extractive"]
    with contextlib.redirect_stdout(io.StringIO()):
        start = time.perf_counter()
        assert pipeline.main(args) == 0
        first = time.perf_counter() - start
        batch = next((root / "output").glob("*/batch.json"))
        assert read_json(batch)["completed"] == 20
        start = time.perf_counter()
        assert pipeline.main(args) == 0
        resumed = time.perf_counter() - start
        start = time.perf_counter()
        path, skipped = build_library(batch.parent)
        assert not skipped
        indexed = time.perf_counter() - start
    print(
        f"36,000 synthetic captions · first {first:.2f}s · repeat {resumed:.2f}s · index {indexed:.2f}s"
    )
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 390, "height": 844})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(path.as_uri())
            assert page.locator("article").count() == 20
            page.locator("input").fill("通过率")
            page.locator("mark").first.wait_for()
            assert page.locator("mark").count() == 60
            page.locator("input").fill("本讲总结第18例")
            page.locator("#count").filter(has_text="匹配 1 节").wait_for()
            page.locator(".hit").click()
            page.locator("#seg-1756.current").wait_for()
            assert page.locator("h1").inner_text().endswith("18讲")
            assert page.evaluate("document.body.scrollWidth <= innerWidth")
            page.keyboard.press("/")
            page.locator("#search").fill("通过率")
            page.locator("mark").first.wait_for()
            assert not errors, errors
        finally:
            browser.close()
    print("Cross-lesson search and deep link passed.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        run(Path(work))
