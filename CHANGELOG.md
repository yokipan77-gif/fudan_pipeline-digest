# 版本记录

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
