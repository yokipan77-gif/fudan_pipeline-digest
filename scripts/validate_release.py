"""Check the publishable tree and the contents of the built wheel, without accessing user data."""

import argparse
import re
import subprocess
import tarfile
import tempfile
import zipfile
from html.parser import HTMLParser
from pathlib import Path

from scripts.showcase import ENGLISH_SAMPLE, SAMPLE, SHOWCASE, english_report, model_example
from src import __version__
from src.common import fingerprint, read_json
from src.jobs import demo


def check(condition, message):
    if not condition:
        raise SystemExit(message)


class OfflineReport(HTMLParser):
    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in {"href", "src", "action", "srcset"} and value:
                check(value.startswith("#"), f"Unexpected external reference in demo: {tag}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wheel", type=Path)
    args = ap.parse_args()
    root = Path(__file__).resolve().parents[1]
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode().split("\0")
    unwanted = re.compile(
        r"(?:^|/)(?:cookies|output|logs|cache|\.checkpoints|\.venv|user-data)/"
        r"|(?:^|/)(?:config\.json|\.env.*|cookie-header\.txt|state\.json|meta\.json|batch\.json)$"
        r"|\.(?:wav|mp[34]|mkv|opus|ogg|m4a|flac|vtt|srt|gguf|safetensors|bin|log)$",
        re.I,
    )
    for name in filter(None, tracked):
        check(not unwanted.search(name), f"Unexpected private artifact: {name}")
        file = root / name
        if file.suffix not in {".png", ".gif", ".jpg"}:
            text = file.read_text(encoding="utf-8")
            check(
                not re.search(r"(?:sk-[a-zA-Z0-9_-]{24,}|gh[pousr]_[A-Za-z0-9]{28,})", text),
                f"Check for embedded credentials in {name}",
            )
            if name.endswith(".md"):
                for link in re.findall(r"\]\(([^)]+)\)", text):
                    if not link.startswith(("https://", "http://", "mailto:", "#")):
                        target = file.parent / link.split("#")[0]
                        check(target.exists(), f"Broken link in {name}: {link}")
    check(
        read_json(SAMPLE / ENGLISH_SAMPLE.name) == read_json(ENGLISH_SAMPLE), "Stale English transcript"
    )
    for name in ("qwen3-4b.json", "qwen3-4b.en.json"):
        sample = read_json(SHOWCASE / name)
        checksum = sample.pop("_checksum")
        check(checksum == fingerprint(sample), f"Changed model output snapshot {name}")
    with tempfile.TemporaryDirectory() as temp:
        english = english_report(Path(temp)).read_text(encoding="utf-8")
        OfflineReport().feed(english)
        check(
            english == ENGLISH_SAMPLE.with_suffix(".html").read_text(encoding="utf-8"),
            "Rebuild the English example with python -m scripts.showcase",
        )
        page = demo(Path(temp))
        zh = model_example(Path(temp), "zh")
        en = model_example(Path(temp), "en")
        for report, stem in ((page, "preview"), (zh, zh.stem), (en, en.stem)):
            OfflineReport().feed(report.read_text(encoding="utf-8"))
            for ext in ("html", "md"):
                expected = SHOWCASE / f"{stem}.{ext}"
                check(
                    report.with_suffix("." + ext).read_text(encoding="utf-8")
                    == expected.read_text(encoding="utf-8"),
                    "Rebuild demo with python -m scripts.showcase",
                )
    if args.wheel:
        wheel = args.wheel
        dist = f"fudan_pipeline_digest-{__version__}"
        if wheel.is_dir():
            with tarfile.open(wheel / f"{dist}.tar.gz") as source:
                files = set()
                for member in source:
                    check(member.name.startswith(dist + "/") or member.name == dist, "Bad source path")
                    path = member.name[len(dist) + 1 :]
                    check(not unwanted.search(path), f"Unexpected source artifact: {path}")
                    check(member.isdir() or member.isfile(), "Unexpected source link")
                    files.add(path)
                for required in (
                    "src/sample/transcript.json",
                    "src/sample/simpsons-paradox.en.json",
                    "src/assets/library.html",
                    "start.cmd",
                    "install.cmd",
                    "USAGE.md",
                    "docs/MIGRATION.md",
                    "docs/DEMOS.md",
                    "docs/assets/find-a-passage.gif",
                    "docs/showcase/simpsons-paradox.en.json",
                    "docs/showcase/simpsons-paradox.en.html",
                    "docs/showcase/qwen3-4b.en.json",
                    "docs/showcase/qwen3-4b.json",
                ):
                    check(required in files, f"Missing source resource: {required}")
            wheel = wheel / f"{dist}-py3-none-any.whl"
        with zipfile.ZipFile(wheel) as archive:
            check(archive.testzip() is None, "Bad wheel")
            names = set(archive.namelist())
            for name in names:
                check(
                    name.startswith(("fudan_digest/", f"fudan_pipeline_digest-{__version__}.dist-info/"))
                    and not unwanted.search(name),
                    f"Unexpected file in wheel: {name}",
                )
            for subdir in ("assets", "sample"):
                for file in (root / "src" / subdir).glob("*"):
                    check(
                        f"fudan_digest/{subdir}/{file.name}" in names,
                        f"Missing wheel resource: {file.name}",
                    )
                    check(
                        archive.read(f"fudan_digest/{subdir}/{file.name}") == file.read_bytes(),
                        f"Stale resource in wheel: {file.name}",
                    )
    print("Release checks passed.")


if __name__ == "__main__":
    main()
