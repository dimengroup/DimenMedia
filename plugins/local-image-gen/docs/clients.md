# 客户端接入

桌面端入口启动相同的 stdio MCP 服务；云端入口可以连接同一服务提供的 Streamable HTTP 或 SSE 地址。不要把某个客户端的整个 JSON 原样复制给另一个客户端；外层配置格式不同。以下配置生成命令只输出内容，不安装插件、不改用户配置、不写入 API Key。

## 通用准备

在源码目录运行 `uv sync --frozen --python 3.13`，再运行 `uv run --frozen local-image-gen configure` 完成本地设置。不要在聊天里提交 Key。

默认生成器引用当前虚拟环境的绝对 Python 路径：

```sh
uv run --frozen local-image-gen client-config claude
uv run --frozen local-image-gen client-config cursor
uv run --frozen local-image-gen client-config vscode
uv run --frozen local-image-gen client-config codex
```

输出中的路径需要保留，不能换成不确定的 `python3` 或相对路径。也可以给 `client-config` 追加 `--project` 和源码目录的绝对路径，生成绝对 uv 启动路径、独立缓存环境和冻结依赖的启动定义。GUI 应用不一定继承 shell 的 PATH，所以优先使用生成器，而不是手写命令。

## Claude Desktop

### 手动 MCP 配置（不依赖 MCPB runtime）

1. 生成 `client-config claude`。
2. 在 Claude Desktop 的本地 MCP/开发者设置中打开配置文件。
3. 把输出的 `mcpServers.local-image-gen` 合并进去，保留原有服务器和其他字段。不要覆盖整个文件。
4. 按客户端提示重启/重新加载，确认六个工具可见。

常见文件位置：macOS 的 `~/Library/Application Support/Claude/claude_desktop_config.json`，Windows 的 `%APPDATA%\Claude\claude_desktop_config.json`。优先从应用设置定位文件，避免改错发行渠道的配置。

### MCPB 安装包

运行打包脚本后，在 Claude Desktop 的桌面扩展管理中选择安装 `dist/local-image-gen-0.1.1.mcpb`。本包采用 `manifest_version: 0.4`、`server.type: uv`，由支持此格式的宿主管理 Python 依赖。旧版或受组织策略限制时使用手动配置。

不要同时安装 MCPB 和手动添加同一服务，避免出现两套同名工具、不同进程的 job ID 混用。首次安装可能需要网络下载依赖，不能承诺离线一键安装。

参考：[Claude 本地 MCP/扩展文档](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop)、[MCPB UV runtime 规范](https://github.com/modelcontextprotocol/mcpb/blob/main/MANIFEST.md)。

## Cursor

1. 生成 `client-config cursor`。
2. 在 Cursor 的 MCP 设置中添加服务，或把 `mcpServers.local-image-gen` 合并到用户级 `~/.cursor/mcp.json`。项目级可用 `.cursor/mcp.json`。
3. 使用本地 Agent 会话，启用服务并核对工具列表。

项目级配置中如果包含某台电脑的绝对路径，不适合直接分发给其他成员；每台电脑分别生成配置。组织策略、沙箱或工具审批可能阻止启动，按 MCP 日志排查，不应直接关闭所有安全控制。本版本不针对 Cursor Cloud Agents 部署。

参考：[Cursor MCP 接入](https://prod.cursor.com/help/customization/mcp)。

## VS Code / GitHub Copilot

本项目生成的是 **VS Code `servers` 格式**，不是通用 `mcpServers` 格式。

1. 生成 `client-config vscode`。
2. 通过 VS Code 的 `MCP: Open User Configuration` 打开对应的用户配置，或合并到项目 `.vscode/mcp.json`。
3. 合并 `servers.local-image-gen`；保留已有 `servers`、`inputs` 等字段。
4. 在 MCP 管理界面启动服务，并在支持工具的本地 Copilot/Agent 会话启用。

VS Code 不同 agent harness 支持的配置来源不同。使用 portable `.mcp.json` / Copilot 全局配置时，外层需要 `mcpServers`，可复用 `client-config cursor` 的输出；不要把 `servers` 格式直接粘贴进去。若界面未提供旧的用户/工作区配置入口，按当前官方配置向导选择目的地。

SSH、Dev Container、WSL 等远程环境必须在**服务实际运行的位置**安装程序并生成路径；你电脑的绝对路径不一定在远端有效。本地设置页和图片文件也属于服务运行的那台机器。

参考：[添加 MCP 服务](https://code.visualstudio.com/docs/agent-customization/mcp-servers)、[配置格式参考](https://code.visualstudio.com/docs/agents/reference/mcp-configuration)。

## 中国大陆客户端

### 客户端矩阵

下面的接入入口已经由本项目统一生成。`stdio` 表示客户端在本机启动 Python 进程；`HTTP/SSE` 表示客户端连接已经部署的远程 MCP 地址。

| 客户端 | 接入方式 | 配置命令 | 说明 |
| --- | --- | --- | --- |
| Cherry Studio | 本地 stdio | `client-config cherry-studio` | 使用 `mcpServers`、`command`、`args`。 |
| Trae | 本地 stdio | `client-config trae` | 使用 `mcpServers`、`command`、`args`。 |
| Qwen Code | 本地 stdio | `client-config qwen-code` | 使用 `mcpServers`、`command`、`args`。 |
| 通义灵码 | 本地 stdio | `client-config tongyi-lingma` | 使用 `mcpServers`、`command`、`args`。 |
| 腾讯 CodeBuddy | 本地 stdio | `client-config code-buddy` | 使用 `mcpServers`、`command`、`args`。 |
| Kimi Code / CLI | 本地 stdio | `client-config kimi-cli` | 仅适用于提供本地 MCP 配置入口的版本。 |
| 扣子 | 远程 Streamable HTTP / SSE | `client-config coze --remote-url https://HOST/mcp` | 云端不能启动本机进程；需使用自定义远程 MCP 入口。 |
| 豆包 | 远程 Streamable HTTP / SSE | `client-config doubao --remote-url https://HOST/mcp` | 需账号和当前版本开放自定义远程 MCP。 |
| Kimi 网页端 | 远程 Streamable HTTP / SSE | `client-config kimi --remote-url https://HOST/mcp` | Kimi Code 本地形态见上表。 |
| 智谱 | 远程 Streamable HTTP / SSE | `client-config zhipu --remote-url https://HOST/mcp` | 网页/云端形态需自定义远程 MCP 入口。 |

### 本地桌面端和编程客户端

这些客户端通常使用与 Cursor 相同的 `mcpServers` 外层；不要把 VS Code 的 `servers` 外层粘贴进去。

```sh
uv run --frozen local-image-gen client-config cherry-studio
uv run --frozen local-image-gen client-config trae
uv run --frozen local-image-gen client-config qwen-code
uv run --frozen local-image-gen client-config tongyi-lingma
uv run --frozen local-image-gen client-config code-buddy
```

这些命令输出同一个绝对 Python 启动路径。每个客户端都要完成六个工具发现、状态检查和一次经用户同意的真实生图验收，不能只根据“支持 MCP”这一项宣传判断兼容性。

### 云端客户端和工作流平台

扣子、豆包、Kimi 网页端、智谱网页端等不能让云端会话直接启动用户电脑上的 Python 进程。若账号和当前版本提供“自定义远程 MCP”入口，可部署本服务的 HTTP 传输后填写 URL 和 Bearer Token：

```sh
export LOCAL_IMAGE_GEN_MCP_TOKEN=TOKEN
uv run --frozen local-image-gen serve \
  --transport streamable-http \
  --host 0.0.0.0 \
  --port PORT \
  --path /mcp \
  --require-bearer-token \
  --stateless-http \
  --json-response
```

服务默认只绑定 `127.0.0.1`；绑定到其他地址时必须设置 `LOCAL_IMAGE_GEN_MCP_TOKEN`。公网部署还需要在反向代理上提供 HTTPS，云端客户端中填写 `https://HOST/mcp` 和相同的 Bearer Token。若代理转发到 loopback，仍建议加 `--require-bearer-token`。旧客户端若只支持 SSE，可改用 `--transport sse --path /sse --message-path /messages/`，并同时转发 `/sse` 与 `/messages/`。

也可以生成一个不含密钥的通用远程模板：

```sh
uv run --frozen local-image-gen client-config coze --remote-url https://HOST/mcp
uv run --frozen local-image-gen client-config doubao --remote-url https://HOST/mcp
uv run --frozen local-image-gen client-config kimi --remote-url https://HOST/mcp
uv run --frozen local-image-gen client-config zhipu --remote-url https://HOST/mcp
```

模板使用 `mcpServers`、`url` 和 `Authorization` 字段；各平台后台的字段名称可能不同，需要按其界面分别填写。若平台只提供官方市场连接器、禁止自定义远程 MCP，项目端无法通过安装包绕过该限制。

远程模式下，设置页和图片文件位于运行 MCP 服务的机器；先在该机器上完成 API 配置，再由云端客户端调用工具。不要把 API Key 放入云端聊天或共享配置。

## Codex 插件与普通 MCP

### 本地插件市场

项目的 `.codex-plugin/plugin.json`、`.mcp.json` 和 `skills/` 共同组成插件。发行包 `dist/local-image-gen-0.1.1-codex.zip` 保留两个 Skills，声明本地执行。实测 Codex CLI 0.177.1 在本地市场安装后把 `cwd = "."` 解析到插件安装目录，`uv run --isolated --project . --frozen --no-dev` 因此不依赖聊天工作目录。该版本在此流程中会原样传递 `${PLUGIN_ROOT}`，不能依靠它定位文件。

在项目根目录中选择一种方式创建新市场目录。命令需要当前源码对应的 ZIP，并拒绝覆盖已有目录。以下为 macOS / Linux 示例，Windows 请使用 `.venv\Scripts\python.exe`。

```sh
# 本机专用，适用于 Codex 的 PATH 中没有 uv 的情况
.venv/bin/python scripts/prepare_codex.py build/codex-local --local-python

# 可分发版本，需要宿主能找到 uv 并可获取冻结依赖
.venv/bin/python scripts/prepare_codex.py build/codex-portable
```

本机版仅在市场副本中写入当前虚拟环境的绝对 Python 路径。请保留该环境以及它指向的解释器，移动项目后需要重新生成。请勿将本机市场目录分发给别人。通用版保留 ZIP 里的启动配置。

在 Codex 桌面端打开「插件」，从创建菜单选择「添加插件市场」。在「来源」中粘贴上面生成的市场根目录的绝对路径，保留 Git 引用和稀疏路径为空，点击「添加市场」。搜索 **DimenMedia** 并安装。技术标识仍为 `local-image-gen`，已有配置可继续使用。

也可以使用命令行。下面两条命令会修改调用者的 Codex profile，仅在决定安装时执行。若选择通用版，将路径换成 `build/codex-portable`。已安装同名服务时先检查现有配置，避免重复启用。

```sh
codex plugin marketplace add "$PWD/build/codex-local"
codex plugin add local-image-gen@dimenmedia-local
```

进入新会话后可说“使用 DimenMedia 设置生图服务”。只在本机设置页填写地址、Key 和模型。保存后调用 `get_image_config_status` 查看状态。对于慢速中转，优先使用 `start_image_job` 并保留任务 ID，在同一进程中调用 `get_image_job`。超时后先确认服务商处理情况，重复提交可能再次计费。

### 普通 MCP 入口

`client-config codex` 输出 TOML 的 `[mcp_servers.local-image-gen]` 配置，可合并到所用 Codex profile 的配置。不要与插件入口重复启用。此模式不依赖 Skills，工具自身携带完整使用说明。

旧 CODEX_HOME 配置继续作为回退读取，通过新设置页保存后迁移到产品独立目录。

参考：[OpenAI 官方本地插件说明](https://developers.openai.com/plugins/deploy/desktop-only)、[MCP 配置](https://learn.chatgpt.com/docs/extend/mcp)。

## 每个客户端的验收步骤

1. 确认服务能启动、六个工具可见；仅出现“已连接”不算完成验证。
2. 调用 `get_image_config_status`，确认没有暴露 Key。
3. 调用 `configure_image_api`：应立即返回 `awaiting_user`，而不是等待十分钟或宣称配置完成。
4. 在本地页面填写并保存；再次检查状态。没有 `/models` 的服务也应能手动保存模型。
5. 经用户同意后发起一次真实生图；耗时长时使用 `start_image_job` / `get_image_job`。预览是否显示取决于宿主，原图路径必须存在。
6. 确认 PNG/JPEG/WebP 的扩展名与真实格式匹配。
7. 重启客户端，确认配置仍可读取。旧进程的 job ID 不会继续存在，不要据此自动重新计费生图。

仅支持扩展工具的客户端/会话才能使用；管理员禁用 MCP 或模型不能调用工具时，安装包不能绕过这些限制。
