# 从 v1 升级到 v2

[首页](../README.md) · [操作手册](../USAGE.md) · [v1.0.0 源码](https://github.com/yokipan77-gif/fudan_pipeline-digest/tree/v1.0.0)

保留原项目，先把 v2 放到新目录中。运行 `python -m src.pipeline --demo --open` 确认环境。旧版下载过的模型和已有转写可以继续使用。

## 我只想用新版界面看旧笔记

选择旧输出目录中**同时含有 `summary.json` 和 `transcript.json` 的单节文件夹**。不要选择整门课的上级目录。

```bash
python -m src.pipeline --migrate "V1_LESSON_DIR" --output-dir "v2-output" --open
```

命令会把原 JSON、可用的 `meta.json` 和 `audio.opus` / `audio.wav` 复制到 `v2-output/migrated` 下的新目录，重新导出文本和字幕，生成新版 HTML 和 Markdown。它不会修改旧目录、复制登录文件、下载视频或请求模型。重复迁移同一目录时会拒绝覆盖已有结果。

旧笔记可能包含原来的课程链接、个人路径和教师信息。复制保留原始 JSON，分享任何文件前请人工检查。v1 没有逐句引用数据的要点只定位到分段开头。

## 我只有转写，或想重新总结

```bash
python -m src.pipeline --input "V1_LESSON_DIR/transcript.json" --title "第 3 讲" --mode extractive
python -m src.pipeline --input "V1_LESSON_DIR/transcript.json" --title "第 3 讲" --mode local
```

这两条命令都在新位置导入转写。已有旧笔记出现 `_error`、分段缺失或转写已修改时，优先用这种方式。若只有音轨，可直接 `--input "V1_LESSON_DIR/audio.opus"`。需要云端重新归纳时，先阅读[数据去向与费用说明](../USAGE.md#models)。

不要对需要原样保留的旧目录直接运行 `--resume` 或 `--render`，这两个命令会原地更新文件。请先复制或迁移。

## 配置变化

| v1 用法 | v2 处理 |
| --- | --- |
| 默认请求 DeepSeek | 新安装默认在本机选取原句。要调用云端，请选 `--mode ai`，验证授权并设置 `DEEPSEEK_API_KEY`。 |
| `deepseek_summary_model` 指向旧模型 | 旧配置会覆盖新默认值。建议从新版模板开始，按[服务商当前文档](https://api-docs.deepseek.com/quick_start/pricing/)选择模型。 |
| `deepseek_api_key` 保存在本地文件 | DeepSeek 官方地址仍可读取旧字段，优先使用环境变量。自定义 HTTPS 服务商使用独立的 `DIGEST_API_KEY`。 |
| 外部 CDP 代理、浏览器目录和导出 Cookie | 默认改为一次性的专用登录窗口。忽略旧代理、`chrome_devtools_port` 和浏览器目录设置，不再读取旧 Cookie。需要专用调试浏览器时显式传 `--cdp-port`。 |
| 固定 CUDA、FP16 和 batch 16 | 设备与精度默认自动选择，batch 默认 8。旧设置仍然生效。若选择 CPU，请同时使用 `--compute-type int8` 或 `auto`。 |
| 依赖系统 `ffmpeg` | 新默认 `ffmpeg_path` 为 `auto`，优先使用 imageio-ffmpeg。可设置绝对路径。 |
| 输出目录按标题命名 | 改为来源标识和短摘要，防止不同节次标题相同。`--output-dir` 是输出根目录。 |
| `--skip-cookies`、`--skip-download`、`--skip-transcribe` | 保留解析兼容并给出提示。程序自动校验和复用已有阶段。没有匹配缓存时可能重新下载或识别，离线续跑请用 `--resume`。 |
| `--skip-summarize` | 必须已有有效总结。v2 总结与转写不符时会停止。只排版请用 `--render`。 |
| `section_notes.json` 只按条数续跑 | 新版核对转写内容、提示词与模型。旧分段不作为 v2 的有效模型检查点。 |

保留模型最简单的方法是让 `--model` 直接指向旧版完整模型目录。

```bash
python -m src.pipeline --input "lecture.mp4" --model "D:/OldProject/cache/whisper-models/Systran--faster-whisper-large-v3" --local-files-only
```

也可把 `cache_dir` 指向旧版缓存根目录，程序会检查对应的模型子目录。不要把旧配置、Cookie 或真实课程复制进公开仓库。

v2 的公开入口为 CLI 和桌面程序。源码目录下的 `src.auth`、`browser_signed_url`、调试脚本和部分内部 Python 接口已经移除或改写。引用这些内部接口的脚本需要迁移到 `fudan-digest`。
