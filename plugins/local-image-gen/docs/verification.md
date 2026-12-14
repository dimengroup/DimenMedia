# 验证记录

2026-12-12 本地复核使用 macOS Apple Silicon、Python 3.13.18、uv 0.13.6、官方 MCP Python SDK 2.3.0 和 Codex CLI 0.177.1。测试只使用临时 profile、本地回环服务、假凭证和程序生成的测试图片。没有写入用户的客户端配置。

## 自动化覆盖

- Python 参数校验、MCP 工具 schema 的数量/提示词限制。
- 新版协议与 legacy 握手，均使用官方 SDK 客户端启动真实 stdio 子进程。
- 六个工具发现、未配置状态、非阻塞配置页、同步生图、图片 content、后台提交/查询、不重复计费提交。
- 模拟 API 的 Base64 / URL 图片下载、四种真实图片格式、错误 Content-Type、Base64 格式后缀。
- 校验模型与生图请求的 Bearer 凭证、标准完整 URL 和自定义 endpoint。模拟 401、429、500、503、响应超时和带签名的下载失败，核对提交次数、工具错误和捕获的日志。
- file:// 拒绝、非图片/损坏图片拒绝、像素/响应体限制、重定向控制、下载不转发 Key、错误不回显 Key。
- /models 返回 404 后仍可手动保存；也可以跳过模型发现直接保存。
- 本地设置页 token、Host、Origin、过期、切换提供商时不复用旧 Key。
- 新配置文件原子保存/权限、环境覆盖、旧 Codex JSON/env 回退、重新读取配置。
- Claude Desktop、Cursor、VS Code、Codex 以及 Cherry Studio、Trae、Qwen Code、通义灵码、CodeBuddy 的 stdio 生成配置：从无关工作目录实际启动服务并调用状态工具。
- 上述客户端的中英文/桌面别名，以及扣子、豆包、Kimi、智谱的远程模板：验证配置外层、传输类型和不嵌入密钥。
- 远程客户端模板不包含密钥；HTTP 传输的 Bearer Token 中间件拒绝缺失/错误凭证，并允许正确凭证继续进入 MCP 应用。
- 包版本一致性、打包白名单，确保不包含配置、缓存、.venv 或凭证。

## 可复现命令

```sh
uv sync --frozen --python 3.13
uv run --frozen pytest -q
uv run --frozen ruff check src tests scripts server
uv run --frozen ruff format --check src tests scripts server
uv build
uv run --frozen python scripts/build_bundles.py
uv run --frozen python scripts/verify_release.py
# 额外的真实 Codex 安装测试，需要 Codex CLI、uv 以及已缓存的依赖
UV_CACHE_DIR="$(uv cache dir)" uv run --frozen pytest -q tests/codex_smoke.py
```

`verify_release.py` 核对四个包的源码和 SHA-256 摘要，在独立环境中按锁文件离线安装依赖、安装 wheel 并运行 `uv pip check`。它从含空格和中文的临时目录启动 wheel、Codex ZIP 和 MCPB UV 入口。每种入口均测试新版与 legacy 协议。

`tests/codex_smoke.py` 独立运行。若 CLI 不在 PATH，可通过 `DIMENMEDIA_CODEX_BIN` 指定其绝对路径。uv 管理的 Python 若不在默认位置，请设置 `UV_PYTHON_INSTALL_DIR`。测试在独立目录运行本地市场安装与 Codex app-server，分别检验原始 ZIP 和不依赖宿主 uv 的本机市场。调用六个工具，使用本机设置页保存模拟配置，检查两张图片的字节、两次 POST 和重复查询结果。测试不发送模型对话请求。

## 明确尚未验证的部分

- 没有把服务安装/写入用户实际的 Claude Desktop、Cursor、VS Code 或 Codex 配置；没有进行这些应用内的点击安装、审批弹窗和图片渲染验收。
- 没有调用真实生图提供商，因此没有验证某个模型的可用性、账单或特有参数。
- Windows/Linux 的路径和分发方案已提供，但本机测试不等于跨操作系统实测。
- HTTP 传输提供单服务 Bearer Token，不包含多租户、OAuth、云端图片存储或市场发布。
- MCPB UV runtime 需要兼容的宿主版本；组织策略或旧版客户端可能只能使用手动接入。
