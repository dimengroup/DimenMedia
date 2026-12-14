"""Official MCP SDK boundary. No host-specific protocol or skill dependency."""

from __future__ import annotations

import asyncio
import base64
import json
from contextlib import asynccontextmanager
from typing import Annotated, Any, Literal

from mcp import types
from mcp.server import MCPServer
from pydantic import Field, ValidationError

from . import __version__
from .config import config_status, load_settings
from .errors import ImageGenError
from .images import GenerateRequest, generate, image_preview
from .jobs import GenerationGate, JobStore
from .network import fetch_models
from .setup import SetupManager


def result_content(
    result: dict, *, preview: bool = False, error: bool = False
) -> types.CallToolResult:
    content = [types.TextContent(text=json.dumps(result, ensure_ascii=False, indent=2))]
    images = result.get("result", result)
    if preview and images.get("files"):
        try:
            raw = image_preview(images["files"][0]["path"])
            content.append(
                types.ImageContent(data=base64.b64encode(raw).decode(), mime_type="image/png")
            )
        except Exception:
            pass  # A missing preview must not turn a completed paid request into a retry.
    return types.CallToolResult(content=content, structured_content=result, is_error=error)


def tool_error(exc: Exception) -> types.CallToolResult:
    if isinstance(exc, ImageGenError):
        message = str(exc)
    elif isinstance(exc, ValidationError):
        message = "; ".join(
            f"{'.'.join(map(str, e['loc']))}: {e['msg']}"
            for e in exc.errors(include_input=False, include_context=False)
        )
    else:
        message = "Operation failed. Check local file permissions, configuration and provider status. No automatic retry was performed."
    return result_content({"error": message}, error=True)


def create_server() -> MCPServer:
    setup = SetupManager()
    generation_gate = GenerationGate()
    jobs = JobStore(generation_gate)

    @asynccontextmanager
    async def lifespan(_server):
        try:
            yield {}
        finally:
            setup.close()

    server = MCPServer(
        "local-image-gen",
        version=__version__,
        lifespan=lifespan,
        log_level="WARNING",
        instructions=(
            "Generate images using the user's configured API directly from this computer. "
            "For setup use configure_image_api, then get_image_config_status after the user saves. "
            "Never ask for API keys in chat. For long generation use start_image_job then poll "
            "get_image_job on this same server; do not resubmit a possibly billed request. "
            "Use an absolute output_dir when the user requests a specific workspace; otherwise "
            "use the configured default. Local file paths refer to the server computer. "
            "Preview content may be rendered by the host; always report the original file paths."
        ),
    )
    read_only = types.ToolAnnotations(
        read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
    )
    generation = types.ToolAnnotations(
        read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=True
    )

    @server.tool(annotations=read_only, structured_output=False)
    def get_image_config_status() -> types.CallToolResult:
        """Check image API configuration without revealing keys or contacting the provider."""
        try:
            return result_content(config_status())
        except Exception as exc:
            return tool_error(exc)

    @server.tool(
        annotations=types.ToolAnnotations(
            read_only_hint=False,
            destructive_hint=False,
            idempotent_hint=False,
            open_world_hint=False,
        ),
        structured_output=False,
    )
    def configure_image_api(open_browser: bool = True) -> types.CallToolResult:
        """Open a local credential setup page and return immediately (NOT setup completion).

        Use for 设置生图服务 / configuring or changing the API. The user enters keys only
        in that page on the server computer. After they save, call get_image_config_status.
        Set open_browser=false for headless/manual opening. The page expires after 10 minutes.
        """
        try:
            return result_content(setup.open(open_browser))
        except Exception as exc:
            return tool_error(exc)

    @server.tool(
        annotations=types.ToolAnnotations(
            read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=True
        ),
        structured_output=False,
    )
    async def list_image_models() -> types.CallToolResult:
        """Read the configured provider's model list. Missing /models does not prevent generation."""
        try:
            settings = load_settings()
            settings.require_ready()
            if not settings.api_base:
                raise ImageGenError(
                    "A base URL is needed to list models; endpoint-only generation still works."
                )
            models = await asyncio.to_thread(fetch_models, settings.api_base, settings.api_key)
            return result_content({"models": models, "selected_model": settings.model})
        except Exception as exc:
            return tool_error(exc)

    def register_generation(name: str, background_job: bool):
        async def generate_tool(
            prompt: Annotated[str, Field(min_length=1, max_length=10000, strict=True)],
            model: str | None = None,
            size: str | None = None,
            quality: str | None = None,
            style: str | None = None,
            background: str | None = None,
            n: Annotated[int, Field(ge=1, le=10, strict=True)] = 1,
            response_format: Literal["b64_json", "url"] | None = None,
            output_dir: str | None = None,
            extra_parameters: dict[str, Any] | None = None,
            preview: bool = True,
        ) -> types.CallToolResult:
            try:
                request = GenerateRequest(
                    prompt=prompt,
                    model=model,
                    size=size,
                    quality=quality,
                    style=style,
                    background=background,
                    n=n,
                    response_format=response_format,
                    output_dir=output_dir,
                    extra_parameters=extra_parameters or {},
                    preview=preview,
                )
                if background_job:
                    return result_content(jobs.submit(request))
                result = await asyncio.to_thread(generation_gate.run, generate, request)
                return result_content(result, preview=preview)
            except Exception as exc:
                return tool_error(exc)

        description = (
            "Submit an image generation job and return a job_id immediately. Poll get_image_job "
            "on this same server instead of submitting again. Preferred for slow providers. "
            if background_job
            else "Generate images and wait for completion. This may exceed the host's timeout; "
            "prefer start_image_job for slow providers. Do not automatically retry after timeout. "
        ) + (
            "Uses the user's own configured image API and may incur provider charges. "
            "prompt is required; n is 1–10. output_dir must be absolute or ~-relative; "
            "omit it to use the user's default directory. Only send size/quality/style/background "
            "when requested or supported. extra_parameters cannot override core request fields. "
            "Returns original paths and optionally a small first-image preview. "
            "If configuration is missing, use configure_image_api; never request keys in chat."
        )
        server.tool(
            name=name, description=description, annotations=generation, structured_output=False
        )(generate_tool)

    register_generation("generate_image", False)
    register_generation("start_image_job", True)

    @server.tool(annotations=read_only, structured_output=False)
    def get_image_job(job_id: str, include_preview: bool = True) -> types.CallToolResult:
        """Poll an existing job on this server, without starting another paid request.

        Running jobs should be polled no more often than every five seconds. Jobs are
        process-local and disappear on restart; unknown IDs do not justify automatic retries.
        Completed jobs return file paths and an optional first-image preview.
        """
        try:
            job = jobs.get(job_id)
            return result_content(
                job,
                preview=include_preview and job.get("preview", False),
                error=job["status"] == "failed",
            )
        except Exception as exc:
            return tool_error(exc)

    return server
