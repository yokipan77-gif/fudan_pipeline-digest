# 如何验证 Pipeline Digest 2

[持续集成记录](https://github.com/yokipan77-gif/fudan_pipeline-digest/actions/workflows/ci.yml) · [测试代码](tests) · [操作手册](USAGE.md)

## 先看结果

| 材料 | 如何产生 | 可以检查什么 |
| --- | --- | --- |
| [示例转写](src/sample/transcript.json) | 虚构的 17 句统计学课堂节选 | 输入、时间轴与数字 |
| [人工整理的笔记](docs/showcase/preview.md) | `--demo` 复制随包示例再排版 | 离线页面、章节、阅读与自测体验 |
| [本机 Qwen3 4B 结果](docs/showcase/qwen3-4b.md) | 同一份转写，4 段模型请求和 1 次全课合并 | 实际机器归纳、原文定位与自动填空 |
| [实际输出 JSON](docs/showcase/qwen3-4b.json) | 保存上述本机任务生成的 `summary.json` | 原句编号、建议时间、模型请求统计和生成内容 |

下载 [人工示例 HTML](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.0.0/preview.html) 或 [本机模型 HTML](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.0.0/qwen3-4b.html)，在浏览器里对照阅读。后者展示了未经人工改写的程序输出，只为预览标明了输入为虚构节选。填空题由程序按原句构造。没有在仓库或发布包里放入真实课件、凭证或模型权重。

## 2.1 新增验证

[操作演示](docs/DEMOS.md) · [英文摘录报告](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/simpsons-paradox.en.html) · [英文 Qwen3 4B 报告](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/qwen3-4b.en.html)

- 英文报告由 17 段[虚构转写](docs/showcase/simpsons-paradox.en.json)通过默认摘录生成。浏览器实测 `weights` 命中 5 条，点击 `08:32` 显示全部 17 段，返回时恢复 5 条并聚焦原来的时间。第二道自测的答案是 60%。收藏原句后可导出纯文本，存储被禁用时也可以导出。测试还覆盖跨课定位、手机布局、跟读与缓存切换。
- [原始模型输出](docs/showcase/qwen3-4b.en.json)由本机 llama.cpp、Qwen3 4B Q4_K_M、16,384 上下文、单并发、关闭思考模式、`window_seconds=160` 生成。分段 4 次、归纳 1 次，服务端共报告 2,774 个 token。关闭服务后，相同设置复用缓存通过。预览只替换示例抬头，保留了模型的表述。模型在 `≈ 01:02` 使用了 “significantly higher”，原文只给了比例差，不能推断做过显著性检验。
- 同一台 Windows 机器、faster-whisper large-v3、CUDA FP16、batch 2、词级对齐。本地输入 [Whisper 的 11 秒公开语音样本](https://github.com/openai/whisper/blob/main/tests/jfk.flac)生成可检索英文复习页，实际播放测试通过。另用 [SenseVoiceSmall 的中文语音样本](https://modelscope.cn/models/iic/SenseVoiceSmall/files)验证 HTTPS 直链，英文报告保留了「开放时间早上9点至下午5点」的中文原句。
- 四段演示按实际页面操作录制，第一段使用上述英文语音样本，其余使用虚构统计课。配有英文字幕，静音，未包含真实课堂或源音轨。演示时长不代表运行速度、识别质量或学生节省的时间。

## v2 发布前实测

### 语音到复习页

Windows、Python 3.12.10、NVIDIA GeForce RTX 5070 Ti Laptop GPU、faster-whisper 1.2.1、CTranslate2 4.9.4。另建虚拟环境安装 CUDA 12 的 cuBLAS 和 cuDNN 9，检查缺库提示和安装后的实际推理。使用已有的 faster-whisper large-v3 权重。测试素材取自 [SenseVoiceSmall 的公开中文语音示例](https://modelscope.cn/models/iic/SenseVoiceSmall/files) 中的 `example/zh.mp3`。

- HTTPS 直链 → FFmpeg → CUDA / FP16 → 本机 Qwen3 4B → 离线 HTML 和 Markdown。开启术语提示「开放时间」和词级对齐，5.616 秒语音转写为「开放时间早上9点至下午5点」。两次聊天请求产生的提要保留了 9 点与 5 点，重复原命令复用音轨、转写和总结。
- 使用同一语音的本地 MP4 验证独立环境实际 GPU 推理。另用短素材重复拼接成约 73 秒的输入，验证 30 秒分块、连续时间轴和检查点。CPU 另用 tiny 验证执行路径。
- Chromium 手动测试脚本验证 Opus 和 WAV 回听、跳转与 1.5 倍速。Windows Tk 实际启动并完成示例、处理选项、资料库、取消云端流程和本机字幕任务。`install.cmd --gpu` 在项目虚拟环境实际运行完成。

这组检查用于发现接口和环境问题。短语音或重复片段不能评估长课准确率、方言、多人讨论、学科术语或不同硬件的吞吐量。首次加载模型的时间也不适合作为长期速度。

### 本机模型归纳

实际使用 [Qwen3-4B GGUF](https://modelscope.cn/models/Qwen/Qwen3-4B-GGUF) 和 llama.cpp 的回环 HTTP 服务，单并发、上下文 16,384、关闭思考模式，服务模型别名 `qwen3:4b`。本次运行服务端累计报告 3,497 个 token。换服务、量化、模型版本或随机种子可能改变结果。

可在项目目录下新建 `config.qa.local.json` 并把地址和实际服务端口对应起来。

```json
{
  "mode": "local",
  "local_base_url": "http://127.0.0.1:11434/v1",
  "local_model": "qwen3:4b",
  "window_seconds": 180
}
```

```bash
python -m src.pipeline --config config.qa.local.json --input src/sample/transcript.json --title "辛普森悖论" --open
```

人工核对本次结果，A、B 总通过率分别约为 35.5% 和 74.5%，分组比较方向反转，等权后分别为 60% 和 50%，仍保留「不能据此证明复习方法提高成绩」的限定。个别要点合并了多句，时间仅能带你到相关上下文。若模型短答不能直接在原句中找到，程序可能改用填空。对其他任务的事实可靠性没有统计保证。

### 长课与检索

`python -m scripts.scale_check` 会在临时目录生成 20 份各含 1,800 条的虚构字幕，约 40 小时的模拟时间轴。它执行本机摘录、重复运行、建立跨课索引，再用 390 像素宽的 Chromium 页面搜索常见词和唯一短语，验证跳转到第 18 讲第 1,757 句。运行后删除临时数据。此项不运行 Whisper 或聊天模型。

## 可重复的自动检查

在已激活的隔离环境、项目根目录运行。仅单元测试时无需 Playwright，可指定 `--ignore=tests/test_browser.py`。

```bash
python -S -m src.pipeline --demo
python -m pip install ".[dev,browser]" numpy
python -m playwright install chromium
python -m ruff check src tests scripts
python -m ruff format --check src tests scripts
python -m pytest -q
python -m scripts.scale_check
python -m build
python -m scripts.validate_release --wheel dist
```

测试在临时目录中运行，移除继承的模型密钥。模拟 HTTP 服务只绑定回环地址。浏览器用路由拦截构造登录跳转、课程目录、模拟播放器和媒体响应，不使用校园账户。CI 通过 [ci.yml](.github/workflows/ci.yml) 在 Ubuntu 和 Windows 检查 Python 3.10、3.12、3.14，另有独立 Chromium 作业。没有安装浏览器或 NumPy 的本地测试可能跳过相应项目，请留意 pytest 的跳过报告。

| 检查 | 重点 |
| --- | --- |
| [入口与迁移](tests/test_cli.py)、[桌面](tests/test_studio.py) | 路径、互斥、配置、错误信息、保护旧笔记和临时密钥 |
| [媒体](tests/test_media.py)、[转写](tests/test_transcript.py) | 不完整下载、失败不覆盖、显存退避、字节连续、检查点、字幕时间 |
| [平台适配](tests/test_icourse.py)、[浏览器](tests/test_browser.py) | 域名和节次绑定、授权页面模拟、首次 403 后重试、分块传输字节一致、移动端与离线交互 |
| [总结](tests/test_summary.py) | 跨段顺序、引用越界、接口错误、无效 JSON、分层合并与缓存复用 |
| [报告](tests/test_render.py)、[资料库](tests/test_library.py) | 转义、链接规范化、跨课定位、过期报告、已有文件保护 |
| [发布检查](scripts/validate_release.py) | 跟踪文件与常见密钥样式、相对链接、预览可重建性、源码包和 wheel 资源 |

## 尚需使用者在授权环境确认

**未使用实际校园账户登录，也没有调用付费 DeepSeek 服务。** 模拟不能证明当日 icourse 的认证策略、跨域读取条件或媒体格式与测试环境一致。本机兼容接口和模拟响应不能证明其他服务的并发、余额、上下文和 JSON 行为。没有进行 macOS 图形桌面、所有 GPU 型号或所有浏览器的实机测试。

如果要验证真实课程，先检查登录和正常播放，再用 `--list` 和一个已授权节次进行小范围测试。核对转写起止、随机几个时间跳转和课堂结论，最后才扩大批次。反馈请只附脱敏的环境信息和虚构复现步骤。
