from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .config import config_status
from .errors import ImageGenError
from .integrations import CLIENT_ALIASES, LOCAL_STDIO_CLIENTS, REMOTE_CLIENTS, client_config
from .transport import run_http


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DimenMedia — universal local MCP image service")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="action")
    serve = sub.add_parser("serve", help="Run the MCP server (stdio by default)")
    serve.add_argument(
        "--transport",
        choices=["stdio", "streamable-http", "sse"],
        default="stdio",
        help="Use stdio for desktop clients or HTTP for remote MCP clients",
    )
    serve.add_argument("--host", default="127.0.0.1", help="HTTP bind host")
    serve.add_argument("--port", type=int, default=8000, help="HTTP bind port")
    serve.add_argument("--path", default="/mcp", help="HTTP MCP endpoint path")
    serve.add_argument(
        "--message-path",
        default="/messages/",
        help="SSE message POST path; proxy this path as well when using --transport sse",
    )
    serve.add_argument(
        "--bearer-token",
        help="HTTP bearer token; prefer LOCAL_IMAGE_GEN_MCP_TOKEN to avoid process listings",
    )
    serve.add_argument(
        "--stateless-http",
        action="store_true",
        help="Use stateless Streamable HTTP sessions (only for --transport streamable-http)",
    )
    serve.add_argument(
        "--json-response",
        action="store_true",
        help="Prefer JSON responses for Streamable HTTP clients",
    )
    serve.add_argument(
        "--require-bearer-token",
        action="store_true",
        help="Require LOCAL_IMAGE_GEN_MCP_TOKEN even on loopback (recommended behind a proxy)",
    )
    setup = sub.add_parser("configure", help="Open the local settings page and wait until saved")
    setup.add_argument(
        "--no-browser", action="store_true", help="Print the URL without opening a browser"
    )
    sub.add_parser("status", help="Show configuration status without secrets")
    client = sub.add_parser(
        "client-config", help="Print configuration to merge into a client; never edits it"
    )
    client_names = sorted(set(LOCAL_STDIO_CLIENTS) | REMOTE_CLIENTS | set(CLIENT_ALIASES))
    client.add_argument("client", choices=client_names)
    client.add_argument(
        "--project", help="Use uv with this absolute source project instead of the installed Python"
    )
    client.add_argument(
        "--remote-url",
        help="Remote MCP URL for cloud-client templates (for example https://HOST/mcp)",
    )
    client.add_argument(
        "--token-env",
        default="LOCAL_IMAGE_GEN_MCP_TOKEN",
        help="Environment variable name used by a remote config header",
    )
    client.add_argument(
        "--remote-transport",
        choices=["streamable-http", "sse"],
        default="streamable-http",
        help="Remote transport type for cloud-client templates",
    )
    args = parser.parse_args(argv)
    try:
        if args.action in {None, "serve"}:
            from .server import create_server

            transport = getattr(args, "transport", "stdio")
            if transport == "stdio":
                create_server().run(transport="stdio")
            else:
                run_http(
                    create_server(),
                    transport=transport,
                    host=getattr(args, "host", "127.0.0.1"),
                    port=getattr(args, "port", 8000),
                    path=getattr(args, "path", "/mcp"),
                    message_path=getattr(args, "message_path", "/messages/"),
                    bearer_token=getattr(args, "bearer_token", None),
                    require_auth=getattr(args, "require_bearer_token", False),
                    stateless_http=getattr(args, "stateless_http", False),
                    json_response=getattr(args, "json_response", False),
                )
        elif args.action == "status":
            print(json.dumps(config_status(), ensure_ascii=False, indent=2))
        elif args.action == "client-config":
            config = client_config(
                args.client,
                args.project,
                remote_url=args.remote_url,
                token_env=args.token_env,
                remote_transport=args.remote_transport,
            )
            print(
                config
                if isinstance(config, str)
                else json.dumps(config, ensure_ascii=False, indent=2)
            )
        else:
            from .setup import SetupManager

            manager = SetupManager()
            try:
                result = manager.open(not args.no_browser)
                print(result["setup_url"], flush=True)
                print(
                    "Open on this computer; waiting for settings to be saved. Do not share this URL.",
                    flush=True,
                )
                manager.session.done.wait()
                return 0 if manager.session.saved else 1
            finally:
                manager.close()
    except ImageGenError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0
