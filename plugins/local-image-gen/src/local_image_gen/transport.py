"""HTTP transport helpers for clients that cannot launch a local stdio process."""

from __future__ import annotations

import hmac
import ipaddress
import os
from collections.abc import Awaitable, Callable
from typing import Any

from .errors import ImageGenError

ASGIApp = Callable[
    [dict[str, Any], Callable[..., Awaitable[None]], Callable[..., Awaitable[None]]],
    Awaitable[None],
]


def _is_loopback(host: str) -> bool:
    """Return whether *host* only binds to the local machine."""

    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class BearerAuthMiddleware:
    """Protect an MCP ASGI app with a fixed bearer token.

    The token is accepted only in the Authorization header. Query-string tokens are
    deliberately unsupported because proxies and access logs commonly record URLs.
    """

    def __init__(self, app: ASGIApp, token: str):
        if (
            not isinstance(token, str)
            or not token
            or any(not 33 <= ord(char) <= 126 for char in token)
        ):
            raise ImageGenError(
                "A non-empty printable bearer token without whitespace is required."
            )
        self.app = app
        self.token = token

    async def __call__(self, scope: dict[str, Any], receive, send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        authorization = b""
        for name, value in scope.get("headers", []):
            if name.lower() == b"authorization":
                authorization = value
                break
        try:
            supplied = authorization.decode("latin-1")
        except UnicodeDecodeError:
            supplied = ""
        scheme, separator, credentials = supplied.partition(" ")
        if (
            scheme.lower() != "bearer"
            or separator != " "
            or not hmac.compare_digest(credentials, self.token)
        ):
            body = b"Unauthorized"
            await send(
                {
                    "type": "http.response.start",
                    "status": 401,
                    "headers": [
                        (b"content-type", b"text/plain; charset=utf-8"),
                        (b"content-length", str(len(body)).encode("ascii")),
                        (b"www-authenticate", b"Bearer"),
                        (b"cache-control", b"no-store"),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": body})
            return
        await self.app(scope, receive, send)


def _validate_path(path: str) -> str:
    if not isinstance(path, str):
        raise ImageGenError("MCP HTTP path must be a single absolute path without a query.")
    if not path.startswith("/"):
        path = "/" + path
    if "?" in path or "#" in path or "//" in path:
        raise ImageGenError("MCP HTTP path must be a single absolute path without a query.")
    return path


def run_http(
    server,
    *,
    transport: str,
    host: str = "127.0.0.1",
    port: int = 8000,
    path: str = "/mcp",
    message_path: str = "/messages/",
    bearer_token: str | None = None,
    require_auth: bool = False,
    stateless_http: bool = False,
    json_response: bool = False,
) -> None:
    """Run an MCP HTTP server, requiring auth before binding beyond loopback."""

    if transport not in {"streamable-http", "sse"}:
        raise ImageGenError(f"Unsupported HTTP transport: {transport}")
    if not 1 <= port <= 65535:
        raise ImageGenError("MCP HTTP port must be between 1 and 65535.")
    path = _validate_path(path)
    message_path = _validate_path(message_path)
    token = bearer_token or os.environ.get("LOCAL_IMAGE_GEN_MCP_TOKEN")
    if (require_auth or not _is_loopback(host)) and not token:
        raise ImageGenError(
            "A bearer token is required for this MCP HTTP deployment. "
            "Set LOCAL_IMAGE_GEN_MCP_TOKEN instead of putting secrets in a command line."
        )

    if transport == "sse":
        app = server.sse_app(sse_path=path, message_path=message_path, host=host)
    else:
        app = server.streamable_http_app(
            streamable_http_path=path,
            host=host,
            stateless_http=stateless_http,
            json_response=json_response,
        )
    if token:
        app = BearerAuthMiddleware(app, token)

    import uvicorn

    uvicorn.run(app, host=host, port=port, log_level="warning")
