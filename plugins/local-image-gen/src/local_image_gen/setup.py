"""Short-lived, token-protected local setup UI, independent of any MCP host."""

from __future__ import annotations

import html
import os
import secrets
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .config import (
    DEFAULT_MODEL,
    Settings,
    default_output_dir,
    load_settings,
    normalize_api_base,
    same_provider,
    save_settings,
    saved_settings,
)
from .errors import ImageGenError
from .network import fetch_models

SETUP_TIMEOUT = 600


def setup_page(state: dict, token: str, message: str = "") -> str:
    def esc(value):
        return html.escape(str(value), quote=True)

    options = "".join(
        f'<option value="{esc(model)}"></option>' for model in state.get("models", [])
    )
    if state.get("api_key"):
        hint = "已保存，地址不变时可留空"
    elif state.get("environment_key"):
        hint = "客户端环境变量已提供 Key；如需写入本地设置请在此填写"
    else:
        hint = "仅在此页面填写，不要发到聊天里"
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>DimenMedia 设置</title>
<style>body{{font:16px/1.6 system-ui,sans-serif;background:#f5f6f7;color:#20252a;margin:0}}
main{{max-width:640px;margin:40px auto;padding:0 20px}}form{{background:white;padding:24px;border:1px solid #ddd;border-radius:12px}}
label{{display:block;margin:18px 0 6px;font-weight:600}}input{{box-sizing:border-box;width:100%;padding:10px;border:1px solid #aaa;border-radius:6px;font:inherit}}
button{{font:inherit;border:0;border-radius:6px;padding:10px 16px;margin:20px 8px 0 0;background:#176b4d;color:white;cursor:pointer}}
.note{{font-size:14px;color:#555}}.message{{background:#fff3cd;padding:12px;border-radius:6px}}h1{{font-size:26px}}</style></head>
<body><main><h1>设置生图服务</h1><p>适用于 Codex、Claude Desktop、Cursor、VS Code 等 MCP 客户端。</p>
<p class="note">凭证保存在这台电脑；请求直接发送到你配置的服务商。不是云端设置页。</p>
{f'<p class="message">{esc(message)}</p>' if message else ""}
<form method="post" action="/save?token={token}">
<label for="base">API 地址</label><input id="base" name="api_base" type="url" required placeholder="https://example.com/v1" value="{esc(state["api_base"])}">
<label for="key">API Key</label><input id="key" name="api_key" type="password" autocomplete="off" placeholder="{hint}">
<label for="model">模型（可以直接手动填写）</label><input id="model" name="model" list="models" value="{esc(state["model"])}">
<datalist id="models">{options}</datalist>
<label for="directory">默认保存目录（绝对路径）</label><input id="directory" name="output_dir" value="{esc(state["output_dir"])}">
<button type="submit" formaction="/models?token={token}">读取模型列表</button><button type="submit">保存设置</button>
<p class="note">模型列表接口不可用时，仍可填写模型后直接保存。页面保存不会覆盖客户端启动配置中的环境变量。</p>
</form></main></body></html>'''


class SetupSession:
    def __init__(self, timeout: float = SETUP_TIMEOUT):
        self.initial_message = ""
        try:
            settings = load_settings()
            try:
                saved, _ = saved_settings()
            except ImageGenError:
                saved = {}
        except ImageGenError:
            settings = Settings(output_dir=default_output_dir())
            saved = {}
            self.initial_message = "无法读取原有配置，请重新填写。只有点击保存后才会写入新配置。"
        self.persisted_api_key = (
            str(saved.get("IMAGE_API_KEY", "")).strip()
            if same_provider(saved, settings.api_base, settings.endpoint)
            else ""
        )
        if "IMAGE_API_KEY" in os.environ:
            self.environment_api_key = os.environ["IMAGE_API_KEY"].strip()
        elif "ORIGIN_API_KEY" in os.environ:
            self.environment_api_key = os.environ["ORIGIN_API_KEY"].strip()
        else:
            self.environment_api_key = ""
        self.effective_api_key = settings.api_key or self.environment_api_key
        self.state = {
            "api_base": settings.api_base,
            # Never put an environment-only key into the state used for saving.
            "api_key": self.persisted_api_key,
            "environment_key": bool(self.environment_api_key),
            "model": settings.model or DEFAULT_MODEL,
            "output_dir": settings.output_dir,
            "models": [],
        }
        self.token = secrets.token_urlsafe(32)
        self.saved = False
        self.done = threading.Event()
        self.lock = threading.Lock()
        self.deadline = time.monotonic() + timeout
        session = self

        class Handler(BaseHTTPRequestHandler):
            def setup(self):
                super().setup()
                self.connection.settimeout(5)

            def log_message(self, *_args):
                # Tokens and form fields must not end up in access logs.
                pass

            def allowed(self) -> bool:
                query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                tokens = query.get("token", [])
                origin = self.headers.get("Origin")
                return (
                    not session.done.is_set()
                    and time.monotonic() < session.deadline
                    and self.headers.get("Host") == session.authority
                    and (origin is None or origin == session.origin)
                    and len(tokens) == 1
                    and secrets.compare_digest(
                        tokens[0].encode("utf-8"), session.token.encode("ascii")
                    )
                )

            def page(self, body: str, status: int = 200):
                raw = body.encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
                )
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                if not self.allowed():
                    self.send_error(403)
                    return
                if urllib.parse.urlsplit(self.path).path != "/":
                    self.send_error(404)
                    return
                with session.lock:
                    self.page(setup_page(session.state, session.token, session.initial_message))

            def do_POST(self):
                if not self.allowed():
                    self.send_error(403)
                    return
                route = urllib.parse.urlsplit(self.path).path
                if route not in {"/models", "/save"}:
                    self.send_error(404)
                    return
                if (
                    self.headers.get("Content-Type", "").split(";", 1)[0]
                    != "application/x-www-form-urlencoded"
                ):
                    self.send_error(415)
                    return
                try:
                    length = int(self.headers.get("Content-Length", "-1"))
                    if not 0 <= length <= 65536:
                        raise ValueError
                except ValueError:
                    self.send_error(413)
                    return
                fields = urllib.parse.parse_qs(
                    self.rfile.read(length).decode("utf-8", errors="replace")
                )
                values = {k: v[-1].strip() for k, v in fields.items() if v}
                with session.lock:
                    if not self.allowed():
                        self.send_error(403)
                        return
                    try:
                        base = normalize_api_base(values.get("api_base", ""))
                        submitted_key = values.get("api_key", "")
                        if not submitted_key and base != session.state["api_base"]:
                            raise ImageGenError(
                                "更换 API 地址时必须重新填写 Key，避免把旧 Key 发给其他服务。"
                            )
                        key = submitted_key or session.effective_api_key
                        if not key:
                            raise ImageGenError("请输入 API Key。")
                        if submitted_key:
                            session.persisted_api_key = submitted_key
                            session.effective_api_key = submitted_key
                        session.state.update(
                            api_base=base,
                            api_key=session.persisted_api_key,
                            environment_key=bool(session.environment_api_key),
                            model=values.get("model", ""),
                            output_dir=values.get("output_dir", ""),
                        )
                        if route == "/models":
                            try:
                                session.state["models"] = fetch_models(base, key)
                                message = "已读取模型；请选择或手动填写，然后保存。"
                            except ImageGenError as exc:
                                # Keep the SAME editable form and save button available.
                                session.state["models"] = []
                                message = f"读取模型失败：{exc} 仍可手动填写模型并保存。"
                            self.page(setup_page(session.state, session.token, message))
                        else:
                            save_settings(
                                base,
                                submitted_key or (session.persisted_api_key or None),
                                session.state["model"],
                                session.state["output_dir"],
                            )
                            self.page(
                                '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>设置已保存</title><h1>设置已保存</h1><p>可以关闭此页面，回到 AI 客户端检查配置并生成图片。</p></html>'
                            )
                            session.saved = True
                            session.done.set()
                    except ImageGenError as exc:
                        self.page(setup_page(session.state, session.token, str(exc)), 400)
                    except Exception:
                        self.page(
                            setup_page(
                                session.state, session.token, "保存失败，请检查本地目录权限。"
                            ),
                            500,
                        )

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.server.timeout = 0.25
        self.authority = f"127.0.0.1:{self.server.server_port}"
        self.origin = f"http://{self.authority}"
        self.url = f"{self.origin}/?token={self.token}"
        self.thread = threading.Thread(target=self._run, name="image-gen-setup", daemon=True)
        self.thread.start()

    def _run(self):
        try:
            while not self.done.is_set() and time.monotonic() < self.deadline:
                self.server.handle_request()
        finally:
            self.done.set()
            self.server.server_close()

    def close(self):
        self.done.set()
        self.thread.join(timeout=2)


class SetupManager:
    def __init__(self):
        self.session: SetupSession | None = None
        self.lock = threading.Lock()

    def open(self, open_browser: bool = True) -> dict:
        with self.lock:
            if self.session is None or self.session.done.is_set():
                self.session = SetupSession()
            session = self.session
        if open_browser:

            def launch():
                try:
                    webbrowser.open(session.url)
                except Exception:
                    pass  # The returned URL remains usable when browser launch fails.

            threading.Thread(target=launch, name="image-gen-browser", daemon=True).start()
        return {
            "status": "awaiting_user",
            "setup_url": session.url,
            "expires_in_seconds": max(0, int(session.deadline - time.monotonic())),
            "message": "Open this URL on the computer running the MCP service. Enter credentials there, not in chat. Setup is NOT complete until saved; use get_image_config_status afterwards.",
        }

    def close(self):
        if self.session:
            self.session.close()
