# Contributing to Pipeline Digest · 参与开发

[English quick start](docs/README.en.md) · [中文使用手册](USAGE.md) · [隐私与安全](SECURITY.md)

## Try one task · 试用一个功能

[Download the fictional English lesson](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/simpsons-paradox.en.html) and open the file in a browser. Search for `weights`, select `08:32` and read the lines around it. Can you return to the five matches without typing the query again? Tell us which step worked or where you stopped. No installation or audio is needed.

用浏览器打开[中文示例](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/preview.html)，搜索“权重”，点击时间查看前后文，再返回匹配项。哪一步最顺手，哪个操作让你停下来找了一会儿？写一句就好。

| What you want to share · 反馈内容 | Where to send it · 入口 |
| --- | --- |
| A step you tried, including an unfinished attempt · 成功或中途停下的体验 | [Trial feedback · 试用反馈](https://github.com/yokipan77-gif/fudan_pipeline-digest/issues/new?template=trial.yml) |
| Steps to reproduce a problem with made-up inputs · 用虚构输入复现问题 | [Bug report · 反馈问题](https://github.com/yokipan77-gif/fudan_pipeline-digest/issues/new?template=bug.yml) |
| One task that could be easier, with an example · 一个具体的使用场景和例子 | [Feature request · 改进建议](https://github.com/yokipan77-gif/fudan_pipeline-digest/issues/new?template=feature.yml) |

Issues are public. Use English or Chinese. Keep real lectures, generated reports, transcripts, signed URLs, cookies, credentials, local paths and full logs private. If you discover exposed credentials, revoke them and contact the maintainer privately.

Issue 对所有人公开。中英文均可。请勿上传真实课程、生成的报告、逐字稿、签名链接、Cookie、凭据、私人路径、完整日志或网络记录。若发现密钥泄露，请先撤销密钥，再私下联系维护者。

## Small contributions · 可以从这里开始

- **Review the notes.** Compare the example with the [17 English passages](docs/showcase/simpsons-paradox.en.json). Flag a confusing question or an incorrect link by giving its timestamp and the expected passage.
- **Check accessibility.** Try search → context → back using only a keyboard or a screen reader. Report the browser, the key you pressed and where focus landed. A minimal regression test belongs in [tests/test_browser.py](tests/test_browser.py).
- **Check caption handling.** Try a two-line WebVTT cue containing an ampersand and a non-ASCII word. Compare text and timestamps after exporting and reloading. [tests/test_transcript.py](tests/test_transcript.py) shows how to add a small case.

可以核对[中文示例原文](src/sample/transcript.json)和笔记的时间是否对应，只用键盘体验搜索、查看上下文和返回，也可以用虚构的两行 WebVTT 字幕验证导入和导出是否保留符号及时间。欢迎先提交复现步骤，或补一条回归测试。

## Local development · 本地开发

With Python 3.10+ in a checkout, run `python -m venv .venv` and activate the environment for your shell.

在源码根目录用 Python 3.10 或更高版本执行 `python -m venv .venv`，按系统选择一条激活命令。

| Shell | Activation command · 激活命令 |
| --- | --- |
| Windows PowerShell | `.\.venv\Scripts\Activate.ps1` |
| macOS / Linux | `source .venv/bin/activate` |

```bash
python -m pip install ".[dev,browser]" numpy
python -m playwright install chromium
python -m src.pipeline --demo
python -m src.pipeline --demo --output-language en
python -m pytest -q
python -m ruff check src tests scripts
python -m ruff format --check src tests scripts
```

Install `.[asr]` for speech work. Keep unit tests independent of GPUs, model downloads, live services, personal configuration, caches and credentials. Use fictional inputs and mock browser routes.

语音开发另装 `.[asr]`。普通单元测试不需要 GPU、模型、真实网站或 API 密钥。请使用虚构输入和模拟路由，避免依赖个人配置、缓存或外部账户。

## Before a pull request · 提交前

1. Focus on a single behavior. Explain what changed, how to reproduce it, how to recover on failure and which environments you tested. Respect normal sign-in, access and download restrictions.
2. Add a regression test for fixes. Check cache reuse and invalidation when changing transcription, chunking, prompts or summaries.
3. After report layout or script changes, run `python -m scripts.showcase --screenshots`. Keep the provenance of recorded model outputs, including [the Qwen3 4B snapshot](docs/showcase/qwen3-4b.json). Recheck any corresponding snapshots if sample inputs change.
4. Run `python -m scripts.scale_check` for library changes. For a release, run `python -m build` and `python -m scripts.validate_release --wheel dist` in a Git checkout.
5. Inspect `git diff --cached --check` and `git diff --cached --name-only`. Keep media, personal data, secrets, logs, configuration and output folders out of commits. Use synthetic examples for screenshots.

一次修改聚焦一个行为。写明入口、配置变化、复现步骤、失败后如何恢复、测试命令和未覆盖的环境。新增平台入口需尊重正常的认证、访问和媒体下载限制。为修复添加回归测试，改动转写、切分、提示词或总结时核对缓存失效条件。

修改模板、样式或脚本后，请用上面的 `scripts.showcase` 命令重建公开示例。保留模型实跑快照的出处，改变示例转写时重新验证对应结果。跨课检索改动需验证规模测试，发布前检查安装包。检查暂存差异和文件列表，避免提交私人材料、密钥、日志、配置或输出目录。截图只用虚构内容。更完整的验证方法见 [TEST.md](TEST.md)。
