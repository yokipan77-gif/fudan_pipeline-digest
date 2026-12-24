# 参与开发

欢迎提交可复现的问题、平台兼容性反馈或改进建议。请先看[使用手册](USAGE.md)和[隐私说明](SECURITY.md)。如果是登录、权限或授权边界问题，请勿上传真实页面或完整网络记录。

## 本地开发

```bash
python -m venv .venv
# Windows PowerShell 运行 .\.venv\Scripts\Activate.ps1
# macOS / Linux 运行 source .venv/bin/activate
python -m pip install ".[dev,browser]" numpy
python -m playwright install chromium
python -m src.pipeline --demo
python -m pytest -q
python -m ruff check src tests scripts
python -m ruff format --check src tests scripts
```

语音开发另装 `.[asr]`。普通单元测试不需要 GPU、模型、真实网站或 API Key。测试不应依赖开发者的 `config.json`、个人缓存或任何外部账户。可使用 [17 句虚构转写](src/sample/transcript.json) 和 [模拟浏览器路由](tests/test_browser.py)。

## 提交前

- 一次修改聚焦一个可验证的行为。解释受影响的入口、配置变化和失败时如何恢复。
- 改动转写、提示词、切分或归纳逻辑时，同时核对缓存失效条件。为本次修复添加回归测试。
- 修改模板、样式或脚本后，用 `python -m scripts.showcase --screenshots` 重建公开示例。`docs/showcase/qwen3-4b.json` 是已记录的模型实跑快照，请保留出处。改变示例转写时也需重新验证对应快照。
- 修改跨课检索时，运行 `python -m scripts.scale_check`。发布前从 Git 工作区运行 `python -m build` 和 `python -m scripts.validate_release --wheel dist`。
- 检查 `git diff --cached --check` 和待提交文件列表。不要提交真实视频、逐字稿、Cookie、API 密钥、私人路径、日志、个人配置或输出目录。报告截图只用虚构内容。

Pull Request 请写清使用场景、修改内容、验证命令和仍未覆盖的环境。新增平台入口需尊重正常的认证、访问和媒体下载限制。更完整的验证方法见 [TEST.md](TEST.md)。
