# Pipeline Digest · 复旦课堂复习笔记

[![Tests](https://github.com/yokipan77-gif/fudan_pipeline-digest/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/yokipan77-gif/fudan_pipeline-digest/actions/workflows/ci.yml)
**[English overview & quick start](docs/README.en.md)** · [中文使用手册](USAGE.md) · [下载 v2.1.0](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/tag/v2.1.0) · [从 v1 升级](docs/MIGRATION.md) · [MIT](LICENSE)

**Turn lecture recordings into searchable offline notes.** Find a phrase, replay the explanation and save just the passages you need for your next study session. Use your own recordings or captions. No Fudan account is required.

[**Try the English lesson**](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/simpsons-paradox.en.html) · [Watch four short demos](docs/DEMOS.md) · [See a real local AI run](docs/showcase/qwen3-4b.en.md) · [Share feedback](https://github.com/yokipan77-gif/fudan_pipeline-digest/issues/new?template=trial.yml)

Open the downloaded HTML in a browser and search for `weights`. Select **08:32** to see how the comparison changes when each test gets equal weight. No install, key or GPU needed.

把你获准处理的 **复旦 icourse 回放、本地音视频或已有字幕** 整理成离线笔记。按关键词找到老师讲过的那句话，点时间回听，把重点原句和时间导出为自己的考前复习单。

语音识别在你的电脑上运行。你可以用 NVIDIA GPU 加速，也可以用 CPU。默认只摘录原句。需要 AI 归纳时，可以选本机大模型或 DeepSeek 等云端服务。

**[下载单文件示例](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/preview.html)**，用浏览器打开，按 `/` 搜索“权重”，再点时间看上下文。示例是虚构的统计学短课，内容经过人工整理，不含真实课堂或音频。

[![Search for weights, open 08:32 in context and return to the five matches · 按关键词找到原句，查看前后文再返回匹配项](docs/assets/find-a-passage.gif)](docs/DEMOS.md)

**试用时哪一步最费劲？** 可以用中文或英文[留一句反馈](https://github.com/yokipan77-gif/fudan_pipeline-digest/issues/new?template=trial.yml)。只用虚构示例描述操作，保护自己的课堂资料。

想判断本机 AI 能做到什么，直接对照同一份输入的 [Qwen3 4B 实跑笔记](docs/showcase/qwen3-4b.md) 和 [17 条原文](src/sample/transcript.json)。[下载实跑 HTML](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/qwen3-4b.html) 可点击时间核对出处。[测试记录](TEST.md) 说明了运行参数及限度。

<details>
<summary>查看中文笔记、搜索和手机自测界面</summary>

![离线复习页，左侧按章节导航，右侧阅读本讲要点和关键概念](docs/assets/readme-hero.png)

<p>
  <img width="74%" src="docs/assets/readme-search.png" alt="深色模式的原文检索">
  <img width="22%" src="docs/assets/readme-quiz.png" alt="手机端展开答案并记录复习进度">
</p>

[示例 Markdown](docs/showcase/preview.md) · [示例转写](src/sample/transcript.json) · [示例笔记](src/sample/summary.json)
</details>

## 第一次用

**只想看看效果**，下载上面的 HTML 就够了。也可以用 Python 3.10+ 从源码生成示例，不需要安装其他包、登录校园网或设置密钥。

```bash
git clone https://github.com/yokipan77-gif/fudan_pipeline-digest.git
cd fudan_pipeline-digest
python -m src.pipeline --demo --open
python -m src.pipeline --demo --output-language en --open
```

**Windows 桌面版**　安装带 Tk 的 Python 后，[下载并解压源码](https://github.com/yokipan77-gif/fudan_pipeline-digest/archive/refs/tags/v2.1.0.zip)。双击 `start.cmd` 就能看示例、导入字幕。要处理视频，先双击 `install.cmd` 选择普通版或 NVIDIA 运行库，再打开 `start.cmd`。安装脚本只在项目目录创建或使用 `.venv`。

**命令行**　推荐 Python 3.12。在项目根目录执行以下命令。终端没有激活虚拟环境时，用虚拟环境内的 Python 运行后续命令。

```bash
python -m venv .venv
# Windows PowerShell 使用 .\.venv\Scripts\Activate.ps1
# macOS / Linux 使用 source .venv/bin/activate
python -m pip install ".[asr,browser]"
python -m src.pipeline --doctor
```

要在 NVIDIA 显卡上转写，若缺少 CUDA 12 的 cuBLAS 和 cuDNN 9，可在同一环境安装 `python -m pip install ".[cuda]"`。[GPU 环境与排错](USAGE.md#gpu)

## 选一条输入

```bash
# 已有字幕，跳过下载和语音识别
python -m src.pipeline --input "lecture.srt" --open

# 本地视频，先用较小的语音模型试跑
python -m src.pipeline --input "lecture.mp4" --model small --open

# 英语录音，生成英文笔记。原文保留录音语言
python -m src.pipeline --input "lecture.mp4" --model small --language en --output-language en --open

# 复旦 icourse，换成你有权访问的实际回放链接
python -m src.pipeline "https://icourse.fudan.edu.cn/livingroom?course_id=COURSE_ID&sub_id=SUB_ID" --open
```

icourse 首次处理会打开专用浏览器窗口，请在其中正常登录并确认可以播放。按学校要求连接校园网或 VPN。**无需导出 Cookie、启动调试端口或另装代理。** 非 icourse 站点支持获准下载的 HTTPS 文件直链，普通网页、受保护的流媒体和播放列表不在支持范围内。

## 选择总结方式

| 参数 | 结果 | 文本会去哪里 |
| --- | --- | --- |
| `--mode extractive`（默认） | 分段摘录原句，适合快速定位和原文填空 | 只在本机 |
| `--mode transcript` | 逐字稿、字幕和搜索页 | 只在本机 |
| `--mode local` | 用本机服务生成提要、概念和自测题 | 仅连接配置的回环地址 |
| `--mode ai` | 调用 DeepSeek 或兼容 API | 转写文本和分段笔记会发送给配置的服务商，可能计费 |

例如，已在本机启动 Ollama 并准备好 `qwen3:4b`，可直接拿示例转写试一下真实的 AI 输出。

```bash
python -m src.pipeline --input src/sample/transcript.json --title "辛普森悖论" --mode local --open
```

[本机模型和云端 API 配置](USAGE.md#models) · [用法与数据流](docs/ARCHITECTURE.md)

## 一节课跑完后

打开终端最后打印的 `summary.html`。双击 HTML 即可阅读，保留同目录的 `audio.opus` 或 `audio.wav` 就能点时间回听。另有 `summary.md`、`transcript.txt`、`.srt`、`.vtt` 和 JSON，方便继续编辑或导入其他工具。

- **找原话**　按 `/` 搜索。章节时间来自转写，`≈` 表示相关原句的建议位置。转写和 AI 总结都可能出错，重要结论请回听。
- **做复习单**　点击逐字稿旁的书签，在「收藏」导出 `review.txt`。文件只包含课名、所选原句和时间。换浏览器或移动网页前记得导出。
- **中断后继续**　重复原命令。程序核对音轨、模型、转写内容和提示词，复用匹配的进度。已有笔记目录也可以用 `--resume` 离线继续。
- **整理一整门课**　用 `--course-id COURSE_ID --list` 查看目录，再用 `--course-id COURSE_ID --all --limit 2` 先试两节。`index.html` 可以查找章节，`batch.json` 记录失败项。
- **跨课找一句话**　用 `--library "笔记上级目录"` 创建离线全文索引。输入关键词，点选原句即可跳到对应节次和时间。这个文件包含多节课的全文，请妥善保管。
- **升级旧笔记**　`python -m src.pipeline --migrate "旧版单节目录"` 会在新目录生成复习页，保留原件。[v2 的默认行为变化](docs/MIGRATION.md)

## 使用边界

只处理你获准下载、转写和整理的内容。能观看课程不一定意味着可以外发转写或公开笔记。云端总结前请确认有相应许可。本机模型服务是否继续向外转发数据，取决于该服务的配置。

请勿上传登录信息、密钥、真实课程、生成的报告或缓存。遇到问题，用虚构数据复现后再[提交 Issue](https://github.com/yokipan77-gif/fudan_pipeline-digest/issues/new/choose)。本项目为个人开源工具，与学校及相关平台无隶属关系。

[版本记录](CHANGELOG.md) · [验证与已知限制](TEST.md) · [参与开发](CONTRIBUTING.md) · [项目反馈统计](docs/ENGAGEMENT.md) · [隐私与安全](SECURITY.md)

作者 **复旦yoki** · [MIT License](LICENSE)
