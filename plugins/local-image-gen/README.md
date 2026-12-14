# DimenMedia

在 Codex 中通过自己的 OpenAI 兼容中转 API 生成和保存图片。服务默认在本机运行，也提供 Claude Desktop、Cursor、VS Code 以及中国大陆常用客户端接入方式。

同一套 Python 核心，不依赖某个客户端的 Skills 或工作目录。请求从 MCP 服务所在机器直接发送到用户配置的 OpenAI-compatible 图片 API，不经过项目作者的中转服务。桌面端使用本地 stdio；需要云端客户端时可选择带 Bearer Token 的 Streamable HTTP 或 SSE。

## 快速开始

已有项目环境和发行包时，可用 `.venv/bin/python scripts/prepare_codex.py build/codex-local --local-python` 创建只适用于本机的插件市场，保留两个 Skills 和六个 MCP 工具。这个入口无需 Codex 在 PATH 中找到 uv。安装步骤见 [Codex 插件接入](docs/clients.md#codex-插件与普通-mcp)。

需要 [uv](https://docs.astral.sh/uv/getting-started/installation/)。在项目根目录运行：

```sh
uv sync --frozen --python 3.13
uv run --frozen local-image-gen configure
```

设置页仅绑定本机 `127.0.0.1`，十分钟后失效。填写 API 地址、Key、模型和保存目录，然后保存。**读取模型列表是可选操作**，没有 `/models` 接口也可手动填写模型并保存。不要把 Key 发到聊天或写进客户端共享配置。

```sh
uv run --frozen local-image-gen status
uv run --frozen local-image-gen client-config codex
uv run --frozen local-image-gen client-config claude
uv run --frozen local-image-gen client-config cursor
uv run --frozen local-image-gen client-config vscode
uv run --frozen local-image-gen client-config cherry-studio
uv run --frozen local-image-gen client-config trae
uv run --frozen local-image-gen client-config qwen-code
uv run --frozen local-image-gen client-config tongyi-lingma
uv run --frozen local-image-gen client-config code-buddy
uv run --frozen local-image-gen client-config kimi-cli
```

这些命令只打印配置，不修改任何客户端设置。它们生成当前环境的绝对 Python 路径，避免 GUI 客户端找不到 PATH、相对工作目录不同、路径含空格等问题。移动项目或重建虚拟环境后需重新生成。

远程客户端使用 `local-image-gen serve --transport streamable-http` 并通过 HTTPS 反向代理暴露 `/mcp`；详细的本地和云端接入位置、Codex 插件安装及验收步骤见 [客户端接入](docs/clients.md)。也可以安装构建后的 wheel 后使用 `local-image-gen` 命令；**当前项目没有发布到 PyPI，不要假定同名线上包就是本项目**。

## MCP 工具

| 工具 | 用途 |
| --- | --- |
| `get_image_config_status` | 检查配置、来源、默认目录和环境覆盖项；不返回 Key，不调用提供商 |
| `configure_image_api` | 打开设置页并立即返回 `awaiting_user`，不阻塞等待用户填写 |
| `list_image_models` | 读取已配置提供商的模型列表；失败不妨碍手填模型 |
| `generate_image` | 同步生图，保留原工具名；保存原图并返回元数据及可选缩略图 |
| `start_image_job` | 提交后台生图任务，立即返回 job ID，适合较慢提供商 |
| `get_image_job` | 查询同一 MCP 服务进程的任务；不会重复调用生图 API |

基础请求字段仍是 `prompt`、`n`、`model`、`size`、`quality`、`style`、`background`、`response_format`、`output_dir`、`extra_parameters`。新增 `preview`，默认返回第一张图片的小尺寸预览；原图均保存到磁盘。客户端是否显示图片由其能力决定，文本路径始终保留。

- `n` 为 1–10；prompt 最多 10,000 字符。
- 默认模型为 `gpt-image-2.6-sunburst`。请确认服务商支持该模型。已保存的模型、环境变量和单次请求中指定的模型优先生效。
- `output_dir` 必须是绝对路径或 `~` 路径。默认保存到 `~/Dimen/DimenMedia`。旧配置中的 `~/Pictures/DimenMedia` 和 `~/Pictures/LocalImageGen` 会按新默认路径读取，已有图片留在原处。其他自定义目录、环境变量和请求指定的目录保持不变。
- `response_format` 不再无条件发送，避免提供商不接受该字段；只在用户/配置显式设置时发送。
- `extra_parameters` 不能覆盖本地请求字段（model、prompt、n、size、quality、style、background、response_format、output_dir、preview），可传入提供商支持的 `output_format` 等字段。
- 任务属于启动它的 MCP 进程，不在多个客户端之间共享。每进程同时最多执行两个生图请求（同步和后台任务共享限制）；完成任务保留最多 24 小时/100 条。退出服务会丢失任务状态，但已保存的图片不会删除。
- **超时或丢失 job ID 不意味着生图未发生。不得自动重试可能已经计费的请求。** 建议至少间隔五秒查询任务。
- `configured: true` 只表示必需配置存在且地址格式有效，不代表远端凭证或模型已通过真实生图验证。

## 配置和旧版兼容

默认配置由 `platformdirs` 放到各平台的用户配置目录：

| 平台 | 默认文件 |
| --- | --- |
| macOS | `~/Library/Application Support/local-image-gen/settings.json` |
| Linux | `${XDG_CONFIG_HOME:-~/.config}/local-image-gen/settings.json` |
| Windows | `%LOCALAPPDATA%\local-image-gen\settings.json` |

`IMAGE_CONFIG_DIR` 可覆盖目录。有效优先级：**显式环境变量 → 新配置文件 → 旧版配置回退**。每次工具调用重新读取配置，不把文件内容永久注入进程环境，因此其他客户端保存后下次调用可见。

新配置不存在时，兼容 `IMAGE_CONFIG_FILE` 指向的 JSON/env 文件、`$CODEX_HOME/local-image-gen.json`、`$CODEX_HOME/local-image-gen.env`（CODEX_HOME 默认 `~/.codex`），以及 `~/.config/local-image-gen/.env`。旧文件只读；通过新设置页保存后写入新目录，旧文件不删除、不覆盖。

继续支持 `IMAGE_API_BASE`、`IMAGE_API_ENDPOINT`、`IMAGE_API_KEY`、`ORIGIN_API_KEY`、`IMAGE_MODEL`、`IMAGE_RESPONSE_FORMAT`、`IMAGE_OUTPUT_DIR`。完整 endpoint 加 Key 可以独立生图，不再强制要求 base URL；读取模型列表需要 base URL。若环境变量覆盖了配置，页面保存不会改变该客户端的环境变量，需要修改其启动设置并重启。

设置页和 `IMAGE_API_BASE` 均可填写 `https://example.com/v1` 或完整的 `https://example.com/v1/images/generations`，插件会拼接一次标准路径。非标准生图路径请用 `IMAGE_API_ENDPOINT` 指定。只通过环境变量更换地址时，插件不会把文件里保存的 Key 直接带到新地址，请同时显式配置对应的凭证。

凭证为本地明文配置，**不是系统钥匙串加密**。POSIX 系统使用 `0600` 文件权限和原子替换；Windows 依赖用户目录 ACL，应保持该目录只对当前用户可读。不要同步、提交或分享配置文件。

## 接口和安全边界

- 生图使用 `POST /images/generations`；可选模型发现使用 `GET /models`。
- 返回 `b64_json` 或 `url`。只保存经 Pillow 验证/解码的 PNG、JPEG、WebP、GIF，扩展名和 MIME 根据真实内容决定，不信任 URL 后缀或 Content-Type。
- 拒绝 `file://`、`data:`、FTP、含用户凭证的 URL。网络地址必须 HTTPS，仅 loopback 允许 HTTP；图片重定向也受此约束。
- API 请求禁用重定向，避免 Bearer Key 被转发。图片下载不携带 API Key，单次下载超时为 120 秒。图片 URL 是提供商给出的外部网络请求，**不是完整的 SSRF 网络沙箱**；只配置可信提供商，受控网络应另加出口规则。
- 网络响应上限 50 MiB、图片上限 4000 万像素；不支持 SVG/任意文件下载。批次中某张失败时清理本次已创建的图片，不删除原有文件。
- 本地设置页校验随机 token、Host 和 Origin，禁止缓存和嵌入；更换 API 地址必须重新输入 Key。
- 远程 MCP HTTP 绑定非 loopback 地址时必须设置 `LOCAL_IMAGE_GEN_MCP_TOKEN`；服务本身不提供 TLS，公网使用时应放在 HTTPS 反向代理后。若代理转发到 loopback，请加 `--require-bearer-token`，避免后端在代理失误时裸奔。
- 不把原始提供商错误正文、API Key 或下载签名 URL写入工具结果/日志。
- 这是有本地文件写权限、可以产生提供商费用的工具。客户端的工具审批和目录权限仍应保留。

## 开发、测试和打包

```sh
uv sync --frozen
uv run --frozen pytest -q
uv run --frozen ruff check src tests scripts server
uv run --frozen ruff format --check src tests scripts server
uv build
uv run --frozen python scripts/build_bundles.py
uv run --frozen python scripts/verify_release.py
```

测试使用临时 HOME、假 Key 和 loopback 模拟 API，不读取真实凭证、不产生生图费用。需要允许本机 loopback 监听。

构建结果位于 `dist/`，包括 Python wheel、sdist、MCPB、保留 Skills 的 Codex ZIP 和 `SHA256SUMS`。打包脚本校验源码一致性，排除虚拟环境和本机设置。MCPB 使用 0.4 的 UV runtime，依赖宿主支持该格式。Codex 通用 ZIP 需要本地执行器和可用的 uv，首次安装可能需要下载依赖。可通过上面的本机市场命令复用已安装依赖。

详细测试边界见 [验证记录](docs/verification.md)。
