"""Print launch definitions; never edit a user's existing client configuration."""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import urlsplit

from .config import validate_url
from .errors import ImageGenError

LOCAL_STDIO_CLIENTS = {
    "claude",
    "cursor",
    "vscode",
    "codex",
    "cherry",
    "trae",
    "qwen",
    "tongyi",
    "codebuddy",
    "kimi-cli",
}

REMOTE_CLIENTS = {"coze", "doubao", "kimi", "zhipu"}

CLIENT_ALIASES = {
    "claude-desktop": "claude",
    "claude desktop": "claude",
    "codex-desktop": "codex",
    "codex desktop": "codex",
    "github copilot": "vscode",
    "copilot": "vscode",
    "cherry-studio": "cherry",
    "cherry studio": "cherry",
    "trae-cn": "trae",
    "qwen-code": "qwen",
    "qwen code": "qwen",
    "tongyi-lingma": "tongyi",
    "通义灵码": "tongyi",
    "code-buddy": "codebuddy",
    "腾讯 codebuddy": "codebuddy",
    "kimi-code": "kimi-cli",
    "kimi code": "kimi-cli",
    "扣子": "coze",
    "豆包": "doubao",
    "kimi-web": "kimi",
    "kimi 网页版": "kimi",
    "智谱": "zhipu",
    "智谱清言": "zhipu",
}


def _canonical_client(client: str) -> str:
    normalized = client.strip().lower()
    return CLIENT_ALIASES.get(normalized, normalized)


def remote_client_config(
    url: str,
    token_env: str = "LOCAL_IMAGE_GEN_MCP_TOKEN",
    transport: str = "streamable-http",
) -> dict:
    """Return a vendor-neutral remote MCP definition without embedding a secret."""

    normalized = validate_url(url, image=True)
    parsed = urlsplit(normalized)
    if "?" in normalized or "#" in normalized or parsed.query or parsed.fragment:
        raise ImageGenError("Remote MCP URL must not contain a query or fragment.")
    if transport not in {"streamable-http", "sse"}:
        raise ImageGenError("Remote transport must be streamable-http or sse.")
    if not isinstance(token_env, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", token_env):
        raise ImageGenError("token-env must be a valid environment variable name.")
    entry = {
        "type": "streamableHttp" if transport == "streamable-http" else "sse",
        "url": normalized,
        "headers": {"Authorization": f"Bearer ${{{token_env}}}"},
    }
    return {"mcpServers": {"local-image-gen": entry}}


def client_config(
    client: str,
    project: str | None = None,
    *,
    remote_url: str | None = None,
    token_env: str = "LOCAL_IMAGE_GEN_MCP_TOKEN",
    remote_transport: str = "streamable-http",
) -> dict | str:
    """Print a launch definition; never edit a user's existing client configuration."""

    client = _canonical_client(client)
    if client in REMOTE_CLIENTS:
        if not remote_url:
            raise ImageGenError(
                f"{client} is a remote-client template. Pass --remote-url https://HOST/mcp."
            )
        return remote_client_config(remote_url, token_env, remote_transport)
    if client not in LOCAL_STDIO_CLIENTS:
        raise ImageGenError("Unsupported client.")

    if project:
        root = Path(project).expanduser().resolve()
        if not (root / "pyproject.toml").is_file() or not (root / "uv.lock").is_file():
            raise ImageGenError("Project must contain pyproject.toml and uv.lock.")
        command = shutil.which("uv")
        if not command:
            raise ImageGenError(
                "uv was not found; install uv or omit --project for the installed package."
            )
        entry = {
            "command": str(Path(command).absolute()),
            "args": [
                "run",
                "--isolated",
                "--project",
                str(root),
                "--frozen",
                "--no-dev",
                "local-image-gen",
                "serve",
            ],
        }
    else:
        # absolute(), not resolve(): dereferencing a venv symlink loses its installed packages.
        entry = {
            "command": str(Path(sys.executable).absolute()),
            "args": ["-m", "local_image_gen", "serve"],
        }
    if client == "vscode":
        return {"servers": {"local-image-gen": {"type": "stdio", **entry}}}
    if client == "codex":
        return (
            "[mcp_servers.local-image-gen]\ncommand = "
            + json.dumps(entry["command"], ensure_ascii=False)
            + "\nargs = "
            + json.dumps(entry["args"], ensure_ascii=False)
            + "\nstartup_timeout_sec = 120\ntool_timeout_sec = 900\n"
        )
    if client in LOCAL_STDIO_CLIENTS - {"vscode", "codex"}:
        return {"mcpServers": {"local-image-gen": entry}}
    raise ImageGenError("Unsupported client.")
