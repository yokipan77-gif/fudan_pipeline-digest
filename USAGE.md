# 使用 Pipeline Digest 2

[首页](README.md) · [安装](#setup) · [输入](#source) · [GPU](#gpu) · [模型](#models) · [输出与恢复](#resume) · [排错](#help) · [v1 迁移](docs/MIGRATION.md)

<a id="setup"></a>
## 安装与自检

先试 [HTML 示例](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/preview.html)。它是一个可以保存到本地的完整复习页，示例不含音频。

源代码需要 Python 3.10 或以上版本，推荐 64 位 Python 3.12。在项目根目录打开终端，先试一条不依赖其他包的命令。

```bash
python -m src.pipeline --demo --open
```

默认 `--demo` 复制已整理的中文示例，`--demo --output-language en` 将英文虚构节选送入本机摘录流程。两种方式均不调用模型。[英文互动示例](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/simpsons-paradox.en.html) · [四段操作演示](docs/DEMOS.md)。要实际测试你的总结服务，请用 `--input src/sample/transcript.json --mode local` 或 `--mode ai`。

### Windows 桌面

1. 下载 [v2 源码 ZIP](https://github.com/yokipan77-gif/fudan_pipeline-digest/archive/refs/tags/v2.1.0.zip) 并完整解压。不要在压缩包预览中启动脚本。
2. 双击 `start.cmd`，点击「体验示例」再点「打开结果」。若找不到 Python，安装带 Tcl/Tk 的 [Python for Windows](https://www.python.org/downloads/windows/)，确保终端能运行 `python --version`。
3. 只处理 SRT、VTT 或转写 JSON 可省略这一步。要处理音视频或 icourse，打开 `install.cmd`，按 `1` 安装普通版。需要 NVIDIA 运行库且有兼容显卡和驱动时按 `2`，下载量较大。脚本在当前目录创建或沿用 `.venv`，不会全局安装依赖。
4. 重新打开 `start.cmd`，点击「检查环境」。选择输入、处理方式、语音模型和输出位置。默认在本机摘取原文。点击「停止」后，应用会在当前步骤返回并报告进度时停止，首次下载模型或等待接口时可能需要一些时间。

「处理选项」可以临时指定语音识别语种、笔记语言、术语、词级对齐、批量上限和聊天模型。窗口关闭后不保存这些选择。选「云端 AI」时请先核对显示的接收方。没有配置云端密钥时，点击「开始云端总结」会弹出隐藏输入框，密钥只在本次任务中使用。

也可在 PowerShell 运行 `.\install.cmd --standard` 或 `.\install.cmd --gpu`。不方便激活虚拟环境时，把下文 `python` 换成 `.\.venv\Scripts\python.exe`。用同一个终端里的环境变量传入密钥时，从该终端运行 `.\start.cmd`。

### 按需安装

```bash
python -m venv .venv
# Windows PowerShell 运行 .\.venv\Scripts\Activate.ps1
# macOS / Linux 运行 source .venv/bin/activate
python -m pip install ".[asr,browser]"
python -m src.pipeline --doctor
```

| 用途 | 安装命令 |
| --- | --- |
| 从源码处理字幕、调用模型、重排笔记 | 无第三方依赖 |
| 安装命令 `fudan-digest` 和 `fudan-digest-studio` | `python -m pip install .` |
| 本地或 HTTPS 音视频 | `python -m pip install ".[asr]"` |
| 加上 icourse 浏览器 | `python -m pip install ".[asr,browser]"` |
| 加上 NVIDIA 运行库 | `python -m pip install ".[asr,browser,cuda]"` |

也可以安装 [Release](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/tag/v2.1.0) 中的 wheel，然后直接使用 `fudan-digest`。例如在 wheel 所在的目录运行以下命令。

```bash
python -m pip install "./fudan_pipeline_digest-2.1.0-py3-none-any.whl[asr,browser]"
fudan-digest --doctor
fudan-digest --demo --open
```

`--doctor` 显示将使用的 FFmpeg、磁盘、可见显卡、可选依赖和模型配置。它不登录、不下载模型，也不验证 API 余额或实际 GPU 推理。缺少可选组件会显示提示，导入字幕不受影响。

### 配置文件和路径

可以直接用命令行。要保存偏好，把 [config.example.json](config.example.json) 复制为 `config.json`，保留需要修改的键即可。配置是 UTF-8 JSON，不支持注释和尾随逗号。

- 命令行选项优先，其次是 `--config FILE` 或当前工作目录的 `config.json`，最后是内置默认值。未指定 `--config` 的 `--demo`、`--library` 和 `--render` 会忽略配置文件。
- 配置文件里的相对路径以该文件的目录为准。命令行传入的输入、现有模型目录和 `--output-dir` 以当前工作目录为准。Windows 路径在 JSON 中建议用 `D:/Models/large-v3` 这样的写法。
- 在桌面版中，处理方式以窗口当前选择为准。打开界面时始终预选本机摘录。
- 不要运行来源不明的配置。`ffmpeg_path` 可以指定本机可执行文件，模型地址决定文本接收方。

<a id="source"></a>
## 输入

### 本地文件与文件夹

```bash
python -m src.pipeline --input "lecture.mp4" --model small --language zh --open
python -m src.pipeline --input "interview.wav" --language auto --mode transcript
python -m src.pipeline --folder "lectures" --limit 2 --output-dir "notes"
```

本地音视频包括 MP4、MKV、MOV、WebM、AVI、M4V、FLV、TS、MP3、M4A、WAV、Opus、Ogg、FLAC、AAC 等，解码能力取决于 FFmpeg。提取第一条音轨。`--folder` 只读第一层可用音视频、SRT 和 VTT，按文件名排序，跳过符号链接、子目录和 JSON。同名视频和字幕会各自处理。

### 已有字幕或转写

```bash
python -m src.pipeline --input "lecture.srt" --title "第 3 讲" --open
python -m src.pipeline --input "lecture.vtt" --mode local
python -m src.pipeline --input src/sample/transcript.json --mode extractive
```

SRT 和 WebVTT 请使用 UTF-8。JSON 最小例子如下，每句有起止秒数和文本，按开始时间递增排列。可以省略总时长。另支持 `00:01:02.300` 形式的时间。

```json
{
  "segments": [
    {"start": 0.2, "end": 4.1, "text": "今天先看两组通过率。"},
    {"start": 4.1, "end": 9.5, "text": "比较时还要注意各组的权重。"}
  ]
}
```

导入字幕不会读取同目录的媒体。已有配套音轨时，可将对齐的 `audio.opus` 或 `audio.wav` 放进新生成的笔记目录，然后 `--render` 让复习页出现播放器。请确保音轨与字幕从同一时刻开始。

### icourse 课程回放

先确认允许下载和转写，按需要连接校园网或校园 VPN。把链接和 ID 占位符换成你有权使用的实际值。URL 两边保留英文双引号。

```bash
python -m src.pipeline "https://icourse.fudan.edu.cn/livingroom?course_id=COURSE_ID&sub_id=SUB_ID&tenant_code=222"
python -m src.pipeline --course-id COURSE_ID --sub-id SUB_ID --browser msedge
python -m src.pipeline --course-id COURSE_ID --list
python -m src.pipeline --course-id COURSE_ID --all --limit 2
```

- 默认通过 Playwright 新开一个临时 Chrome 窗口。请在专用窗口正常登录，必要时点播放。在任务结束前保持窗口打开，勿在这个标签页切换课程。退出后下次可能需要再次登录。`login_timeout` 默认为 180 秒。
- 可选 `--browser msedge`。使用 Playwright 自带的 Chromium 时先执行 `python -m playwright install chromium`，再指定 `--browser chromium`。整门课处理需要图形桌面和对应浏览器。
- `--list` 只查看目录。`--all` 按目录顺序处理状态为可回放的节次。先用 `--limit 2` 验证授权、输出质量和耗时，确定后去掉限制。租户默认 `222`，也可用 `--tenant-code`。单节缓存完整时无需启动浏览器，整门课仍需联网读取目录。
- 默认不导出 Cookie，不写入签名媒体链接。页面只能读取平台正常提供并允许请求的 HTTPS 文件。登录失效、跨域策略、播放器改版、直播或分段流都可能让获取失败。可改用平台允许保存的本地媒体或字幕。
- 已有专用调试浏览器时，选填 `--cdp-port PORT` 连接本机回环端口。只在可信设备和独立浏览器资料目录使用，不要对外开放调试端口。参见 [Chrome 关于调试端口和独立资料目录的说明](https://developer.chrome.com/blog/remote-debugging-port)。此模式不会关闭外部浏览器。

### HTTPS 文件直链

```bash
python -m src.pipeline --url "https://example.org/lecture.mp4" --title "复习课" --keep-video
```

这是格式示例，请换成能直接返回完整音视频文件的可信 HTTPS URL。直链不会带浏览器登录状态或账号密码，跳转地址也必须是 HTTPS。不处理普通网页、需要附加认证的资源、M3U8、DASH 或 DRM。不要在聊天、截图和 Issue 中公开临时链接，终端历史也可能保存参数。

`--keep-video` 保留下载的原始媒体。默认只留转写用的音轨和笔记。URL 内容在服务器端更新后，用 `--force-from download` 获取新版本。直链的完整地址参与任务标识，链接变化会产生新目录。

<a id="gpu"></a>
## GPU 与语音识别

```bash
python -m src.pipeline --doctor --device cuda
python -m src.pipeline --input "lecture.mp4" --device cuda --model large-v3 --batch-size 4 --hotwords "辛普森悖论，加权平均" --word-timestamps
python -m src.pipeline --input "lecture.mp4" --device cpu --compute-type int8 --model small
```

| 参数 | 默认值 | 选择建议 |
| --- | --- | --- |
| `--device` | `auto` | CUDA 可用时优先 GPU。显式 `cuda` 不会悄悄改用 CPU。Apple Silicon 用 CPU 路径。 |
| `--model` | `large-v3` | 可换 `tiny`、`base`、`small`、`medium`、`turbo` 或本地 CTranslate2 目录。先用小模型检查链路。 |
| `--compute-type` | `auto` | CUDA 默认 `float16`，CPU 默认 `int8`。显存紧张时可试 `int8_float16`。 |
| `--batch-size` | `8` | 范围 1–128。推理中遇到显存不足会减半重试当前块，模型本身装不下请换小模型。 |
| `--language` | `zh` | `en` 用于英语。`auto` 以首个有内容的块识别出的语种继续。 |
| `--hotwords` | 空 | 最多 400 字的术语提示，不能保证识别准确。 |
| `--word-timestamps` | 关 | 用词级对齐细化字幕边界，输出仍为句段级，耗时会增加。 |
| `--audio-format` | `opus` | 浏览器无法播放 Opus 时可选 `wav`，占用更多空间。 |

- Windows 推荐在项目虚拟环境里安装 `.[asr,cuda]`。该选项提供 CUDA 12 的 cuBLAS 和 cuDNN 9，不安装显卡驱动。Windows 预检会区分「检测到显卡」和「找不到依赖 DLL」。Linux 用户按 [faster-whisper GPU 指南](https://github.com/SYSTRAN/faster-whisper#gpu) 在启动 Python 前配置动态库搜索路径。
- 语音模型优先使用显式目录、旧版 `cache/whisper-models`、本项目 `cache/huggingface` 和系统 Hugging Face 缓存，缺失时尝试下载。模型下载与 AI 总结服务相互独立。已有权重可用 `--model "D:/Models/large-v3" --local-files-only`。请提供完整的 faster-whisper / CTranslate2 模型目录。
- 完全离线处理时使用本地文件、已缓存模型、`--local-files-only` 和 `--mode extractive` 或 `transcript`。`--local-files-only` 只限制 Whisper 模型下载。
- 配置项 `whisper_block_seconds` 默认 600，范围 30–3600。程序在每块结尾附近寻找低能量位置，不重叠。跨句切分仍可能影响识别。VAD 会略过无语音部分。

## 分开设置录音和笔记语言

`--language` 控制 Whisper 识别的语种，`--output-language` 控制报告、Markdown、批处理索引、跨课检索页和 AI 提示词语言。两项默认均为 `zh`。桌面「处理选项」可单独填写 `en`。命令行提示和桌面控件仍以中文显示。原始转写、摘录、引文与填空会保留原文语言。

```bash
python -m src.pipeline --input "lecture.mp4" --language en --output-language en --model small
python -m src.pipeline --input "lecture.srt" --mode local --output-language en
python -m src.pipeline --library "笔记上级目录" --output-language en --open
```

也可以在 `config.json` 设置 `"output_language": "en"`。示例和跨课检索默认忽略自动发现的配置文件，如需配置请显式传 `--config`。要把已有任务改为英文，运行 `python -m src.pipeline --resume "单节目录" --mode extractive --output-language en`。请根据原先选择保留或调整 `--mode`，切换 AI 语言时若无对应缓存，会重新请求模型。`--render`、`--migrate` 和 `--skip-summarize` 保留原有笔记语言。

<a id="models"></a>
## 总结方式与数据去向

### 本机摘录和只转写

`--mode extractive` 默认在每个时间窗口选取有代表性的原句，能找到合适词语或数字时生成填空。`--mode transcript` 只给出逐字稿和检索。两者都不请求聊天模型。

### 本机大模型

准备兼容 OpenAI Chat Completions 的本机服务。例如安装 [Ollama](https://ollama.com/) 并启动服务，首次下载模型需要联网。

```bash
ollama pull qwen3:4b
python -m src.pipeline --input src/sample/transcript.json --mode local --llm-model qwen3:4b --open
```

默认 `local_base_url` 是 `http://127.0.0.1:11434/v1`，`local_model` 是 `qwen3:4b`。也可使用已启动的 llama.cpp 或其他兼容服务，把这两个值换成服务提供的基地址和模型名。只接受 `127.0.0.1`、`localhost`、`::1`。本机服务若有鉴权，使用环境变量 `DIGEST_LOCAL_API_KEY`。请检查模型实际在本地运行，并了解服务的日志和转发设置。参见 [Ollama 兼容接口说明](https://docs.ollama.com/api/openai-compatibility)。

### DeepSeek 等云端模型

只有选择 `--mode ai` 或在配置内指定 `"mode": "ai"` 才使用云端总结。会发送逐字稿文本、原句编号和分段笔记，不发送音频、浏览器 Cookie 或独立的课程元数据。口述内容本身可能包含个人信息，请先确认允许外发。请求、重试、重新生成都可能计费。

PowerShell 7 可通过隐藏输入设置当前终端的环境变量。用虚构示例验证后再处理授权内容。

```powershell
$env:DEEPSEEK_API_KEY = Read-Host "DeepSeek API key" -MaskInput
python -m src.pipeline --doctor --mode ai
python -m src.pipeline --input src/sample/transcript.json --mode ai --open
Remove-Item Env:DEEPSEEK_API_KEY
```

macOS 或 Linux 的 Bash 可用 `read -rs DEEPSEEK_API_KEY` 输入，再执行 `export DEEPSEEK_API_KEY`。不要把密钥直接写入命令行或提交到仓库。

默认调用 `https://api.deepseek.com` 的 `deepseek-flash`，请求 JSON 格式并关闭思考模式。以服务商的 [模型与计费](https://api-docs.deepseek.com/quick_start/pricing/)、[JSON 输出](https://api-docs.deepseek.com/guides/json_mode/) 和 [思考模式](https://api-docs.deepseek.com/guides/thinking_mode/) 文档为准。

其他服务商需要支持 HTTPS 和 `/chat/completions`。请配置自己的基地址及模型，并将密钥置于 `DIGEST_API_KEY`。程序不会把 `DEEPSEEK_API_KEY` 转发给其他主机。示例中的占位符需要替换。

```json
{
  "mode": "ai",
  "deepseek_base_url": "https://api.example.org/v1",
  "deepseek_summary_model": "YOUR_MODEL",
  "json_mode": true,
  "summary_workers": 1
}
```

### 长课与开销

`--workers` 控制同时总结的段数，默认 1，最大 8。单卡本机服务先用 1。每个分段需一次模型请求，整合另需至少一次，特别长的内容会分层合并。`summary.json` 中的 `generation` 记录该次生成的请求数和服务端报告的 token 数，不能代替实际账单。

| 配置项 | 默认 | 作用 |
| --- | ---: | --- |
| `window_seconds` | 480 | 优先按每段第一句的起点划分时间窗口 |
| `chunk_chars` | 4800 | 单次分段输入的字符预算，包括句子编号和 JSON |
| `reduce_chars` | 12000 | 超出时先分组合并笔记，再形成全课提要 |
| `api_attempts` | 3 | 每个请求的最多尝试次数，包括首次 |
| `deepseek_read_timeout` | 300 | 模型接口网络读写超时，单位秒，本机模式也适用 |

字符数与 token 数不同，请给系统指令与输出留足上下文。接口不接受 `response_format` 时可设 `"json_mode": false`，返回内容仍须能解析为指定 JSON。模型输出结构错误或引用编号越界会触发重试。程序会核对短答内容是否出现在转写中，必要时改用原句填空。命中原文不能证明问题、推理或答案正确。

<a id="resume"></a>
## 输出、编辑与断点恢复

任务结束后，终端会打印实际的结果路径。默认输出在 `output`，每节目录带有短标识，同名文件不会仅凭标题互相覆盖。

| 产物 | 用法 |
| --- | --- |
| `summary.html` | 离线阅读、搜索、回听、自测、收藏、打印当前视图 |
| `summary.md` | 导入 Markdown 笔记工具 |
| `transcript.txt / .srt / .vtt / .json` | 带时间的文本、字幕、可编辑的结构化转写 |
| `audio.opus` 或 `audio.wav` | 与 HTML 同目录时支持音频回听，字幕导入默认没有音轨 |
| `meta.json`、`section_notes.json`、`summary.json` | 课程信息、分段和最终笔记 |
| `state.json`、`.checkpoints/` | 媒体、识别块、模型请求结果及用于校验的记录 |
| `index.html`、`batch.json` | 批量任务的索引、每项状态和失败原因 |
| `library.html` | 用户主动创建的跨课全文检索页 |

按 `/` 搜索，`Esc` 清除。点击搜索结果的时间，页面会显示前后文并保留关键词。点击「返回匹配项」回到原来的结果。有音轨时点击时间还会回听。`≈` 表示近似位置，请核对原文。

点击逐字稿原句右侧的书签，在「收藏」里点击时间即可回到原句。点击「导出复习单」把课名、选中的原句和时间按时间顺序保存为 `review.txt`。文件由浏览器下载，独立于输出目录。浏览器仅在允许时保留收藏位置和自测进度，换浏览器、隐私模式、移动文件或修改逐字稿后可能丢失。请及时导出。

```bash
# 把 LESSON_DIR 换成包含 transcript.json 或 audio.opus 的那一级目录
python -m src.pipeline --resume "LESSON_DIR" --mode local --open
python -m src.pipeline --resume "LESSON_DIR" --mode extractive --force-from summary
python -m src.pipeline --render "LESSON_DIR" --open
python -m src.pipeline --migrate "V1_LESSON_DIR" --open
```

- **中断**　重复原命令。下载中断会重新获取完整文件，已验证的音轨、转写块和总结分段可复用。整门课中某节失败不阻止后续节次，批次结束会返回非零退出码。
- **切换模型或修订转写**　备份后修改 `transcript.json`，用 `--resume` 指定想要的 `--mode`，会重导字幕并按需更新笔记。用原始媒体命令重跑时，手改的转写可能被重建。`--resume` 无需原网站，但选择模型模式仍会调用对应服务。
- **仅修改笔记**　编辑 `summary.json` 中的 `final` 或 `section_notes`，再执行 `--render`。该命令直接覆盖 HTML 和 Markdown，不调用模型。后续重新总结可能覆盖编辑内容。转写已经变化时应先 `--resume`。
- **强制刷新**　原命令加 `--force-from download`、`transcribe` 或 `summary`，重做对应步骤，下游仍按内容校验。已有音轨也可以 `--resume DIR --force-from transcribe`。更换底层模型但服务端模型名未变时，用 `--force-from summary`。
- **文件保管**　报告内含逐字稿和笔记，检查点也能包含课程内容。迁移、分享或清理前先确认授权和备份。仅发 HTML 仍会暴露全文。

### 跨课全文检索

选择桌面版的「创建跨课检索页」，或用以下命令指定包含多个单节目录的文件夹。批量任务可选 `index.html` 所在目录。

```bash
python -m src.pipeline --library "COURSE_DIR" --open
```

只读取下一层含有 `summary.html`、`summary.json` 和 `transcript.json` 的有效新版笔记。排除隐藏目录、符号链接和不匹配的报告，不访问网站或模型。输入关键词可查看每节前 3 个命中的原句，点击后会打开原报告并定位，音频不会自动播放。更新或移动笔记后重新运行命令。检索页会嵌入各节完整逐字稿，原报告仍需保留在相对位置。

<a id="help"></a>
## 排错

| 现象 | 建议操作 |
| --- | --- |
| 没有 `fudan-digest` 命令 | 确认使用了安装包的 Python 环境，或者直接在源码目录运行 `python -m src.pipeline`。 |
| 环境检查显示多个 FFmpeg | `auto` 优先使用 imageio-ffmpeg。检查实际列出的路径，也可指定 `ffmpeg_path`。 |
| GPU 可见但提示缺库 | 先在当前虚拟环境安装 `.[asr,cuda]`，重开程序，检查驱动，最后用短音频实测。 |
| 首次运行卡在模型下载 | 检查 Hugging Face 网络，或指定已完整下载的本地模型目录。首次加载大模型也需要时间。 |
| 登录超时、403、播放器读取失败 | 确认账号、网络和正常播放权限。不要发送 Cookie、签名直链或浏览器记录。可改用已获准的本地副本。 |
| 模型 HTTP 400、401、429 或空响应 | 核对基地址、模型、鉴权、JSON 支持和额度。缩短窗口或减少并发，修正后重复原命令。 |
| 双击报告没有声音 | 确认用浏览器打开，音轨文件与页面同目录。仅字幕和示例没有音频。可尝试 WAV。 |
| 术语或数字识别错误 | 指定语言和术语，打开词级对齐，必要时对照原音修订 JSON 后重新总结。 |

更多选项见 `python -m src.pipeline --help`。报告问题前请阅读 [隐私与安全](SECURITY.md) 和 [测试说明](TEST.md)。
