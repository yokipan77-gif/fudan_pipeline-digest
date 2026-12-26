# 版本记录

## [2.1.0](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/tag/v2.1.0) · 2026-12-26

[English guide](docs/README.en.md) · [54-second tour](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/pipeline-digest-54s.mp4) · [Try the lesson](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/simpsons-paradox.en.html)

- 新增 `--output-language en` 与桌面笔记语言选项。英文示例、报告、Markdown、自测、AI 提示词、批处理索引和跨课检索使用英文。`--language` 继续控制语音识别，默认行为保持中文。
- 点击搜索结果的时间展开上下文，保留关键词并可返回匹配列表。跟读播放时会继续高亮相邻原句。
- 在原句旁添加书签，导出按时间排列的 `review.txt`。收藏仅使用浏览器本地存储，存储受限时可在当前页面临时使用并导出。
- 发布英文提取示例、[本机 Qwen3 4B 输出](docs/showcase/qwen3-4b.en.md)和[四段演示](docs/DEMOS.md)。新增[双语试用反馈](https://github.com/yokipan77-gif/fudan_pipeline-digest/issues/new?template=trial.yml)及[维护者手动统计](docs/ENGAGEMENT.md)，不在复习页内收集使用数据。

旧笔记可运行 `python -m src.pipeline --render "单节目录"` 更新页面功能。更改生成语言需要用 `--resume` 并指定原总结模式。[语言设置](USAGE.md#分开设置录音和笔记语言)

## [2.0.0](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/tag/v2.0.0) · 2026-12-24

### 给 v1 用户

- 新安装默认在本机选取原句。要继续用 DeepSeek，请显式选 `--mode ai`，并确认服务端模型名和授权。
- icourse 默认使用专用登录窗口，移除旧 Cookie 导出、外部代理依赖和签名链接调试脚本。
- 输出路径、缓存规则和部分内部 Python 接口已变化。`--migrate` 复制旧笔记，原目录保留。[升级步骤](docs/MIGRATION.md)

### 新增

- Windows 安装与桌面入口，独立 CLI、Python wheel、零第三方依赖的演示和字幕路径。
- 本地音视频、HTTPS 文件直链、SRT、WebVTT、转写 JSON、文件夹批量和 icourse 目录预览。
- CPU / CUDA 自动选择、热词、词级对齐、低能量切分、显存不足时退避和转写块续跑。
- 本机聊天模型与兼容云端服务。分段引用编号、结构校验、按内容恢复和长课分层汇总。
- 离线搜索、音轨跟读、倍速回听、原文填空、明暗主题、移动端布局、Markdown、SRT 和 VTT 导出。
- `--library` 跨课原文检索，`--doctor` 环境检查，`--resume` 基于已有文件继续，`--render` 无模型重新排版。
- 公开的虚构示例、[Qwen3 4B 实跑记录](docs/showcase/qwen3-4b.md)、跨平台 CI、模拟网站测试和发布包检查。

### 当前边界

实际校园登录和付费云端调用需在个人授权环境内验证。通用网站入口只接收获准下载的 HTTPS 媒体文件。转写、概括与建议定位都可能出错。[测试与限制](TEST.md)

## [1.0.0](https://github.com/yokipan77-gif/fudan_pipeline-digest/tree/v1.0.0)

最初的 icourse 录像、本地 faster-whisper、DeepSeek 分段总结与 HTML 报告工作流。
