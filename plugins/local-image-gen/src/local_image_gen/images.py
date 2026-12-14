"""Provider-neutral generation and validated, atomic image storage."""

from __future__ import annotations

import base64
import binascii
import io
import tempfile
import uuid
import warnings
from pathlib import Path
from typing import Any, Literal

from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .config import Settings, atomic_write, default_output_dir, load_settings
from .errors import ImageGenError
from .network import IMAGE_REQUEST_TIMEOUT, MAX_RESPONSE_BYTES, request_bytes, request_json

FORMATS = {
    "PNG": (".png", "image/png"),
    "JPEG": (".jpg", "image/jpeg"),
    "WEBP": (".webp", "image/webp"),
    "GIF": (".gif", "image/gif"),
}
MAX_PIXELS = 40_000_000
PROTECTED_EXTRA_PARAMETERS = frozenset(
    {
        "model",
        "prompt",
        "n",
        "size",
        "quality",
        "style",
        "background",
        "response_format",
        "output_dir",
        "preview",
        "extra_parameters",
    }
)


class GenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    prompt: str = Field(min_length=1, max_length=10000)
    model: str | None = None
    size: str | None = None
    quality: str | None = None
    style: str | None = None
    background: str | None = None
    n: int = Field(default=1, ge=1, le=10)
    response_format: Literal["b64_json", "url"] | None = None
    output_dir: str | None = None
    extra_parameters: dict[str, Any] = Field(default_factory=dict)
    preview: bool = True

    @field_validator("prompt")
    @classmethod
    def nonblank_prompt(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("prompt cannot be blank")
        return value.strip()

    @field_validator("extra_parameters")
    @classmethod
    def protect_fields(cls, value: dict) -> dict:
        protected = PROTECTED_EXTRA_PARAMETERS.intersection(value)
        if protected:
            names = ", ".join(sorted(protected))
            raise ValueError(f"extra_parameters cannot override: {names}")
        return value


def resolve_output_dir(request: GenerateRequest, settings: Settings) -> Path:
    """Validate and canonicalize the directory before a request is submitted."""

    raw = request.output_dir or settings.output_dir or default_output_dir()
    if not isinstance(raw, str) or any((ord(char) < 32 or ord(char) == 127) for char in raw):
        raise ImageGenError("output_dir must be a valid absolute path or start with ~.")
    try:
        directory = Path(raw).expanduser()
    except (RuntimeError, ValueError) as exc:
        raise ImageGenError("output_dir must be a valid absolute path or start with ~.") from exc
    if not directory.is_absolute():
        raise ImageGenError(
            "output_dir must be absolute or start with ~; there is no shared client working directory."
        )
    try:
        return directory.resolve()
    except (OSError, RuntimeError, ValueError) as exc:
        raise ImageGenError("output_dir must be a valid absolute path or start with ~.") from exc


def validate_image(raw: bytes) -> tuple[str, str, int, int]:
    if not raw or len(raw) > MAX_RESPONSE_BYTES:
        raise ImageGenError("Image is empty or larger than 50 MiB.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as picture:
                image_format = picture.format
                width, height = picture.size
                if image_format not in FORMATS:
                    raise ImageGenError("Supported image formats: PNG, JPEG, WebP and GIF.")
                if width * height > MAX_PIXELS:
                    raise ImageGenError("Image exceeds the 40 megapixel limit.")
                picture.verify()
            # verify() is not a full pixel decode for every format (notably JPEG).
            with Image.open(io.BytesIO(raw)) as picture:
                picture.load()
    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        raise ImageGenError("Provider returned invalid or unsafe image content.") from exc
    extension, mime = FORMATS[image_format]
    return extension, mime, width, height


def save_image(item: dict, output_dir: Path) -> dict:
    if not isinstance(item, dict):
        raise ImageGenError("Image data item must be an object.")
    encoded = item.get("b64_json")
    if encoded:
        if not isinstance(encoded, str) or len(encoded) > (MAX_RESPONSE_BYTES + 2) // 3 * 4:
            raise ImageGenError("Invalid or oversized Base64 image.")
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise ImageGenError("Invalid Base64 image.") from exc
        source = "b64_json"
    elif isinstance(item.get("url"), str):
        # This request never receives an API key, even on redirects.
        raw = request_bytes(item["url"], timeout=IMAGE_REQUEST_TIMEOUT)
        source = "url"
    else:
        raise ImageGenError("Image data must contain b64_json or an HTTP(S) image URL.")
    extension, mime, width, height = validate_image(raw)
    path = output_dir / f"image-{uuid.uuid4().hex}{extension}"
    atomic_write(path, raw)
    return {
        "path": str(path),
        "mime_type": mime,
        "bytes": len(raw),
        "width": width,
        "height": height,
        "source": source,
    }


def prepare_output_dir(directory: Path) -> None:
    """Create and write-test the output directory before making a paid request."""

    try:
        directory.mkdir(parents=True, exist_ok=True)
        if not directory.is_dir():
            raise OSError("output path is not a directory")
        with tempfile.NamedTemporaryFile(
            dir=directory, prefix=".local-image-gen-check-", delete=True
        ):
            pass
    except OSError as exc:
        raise ImageGenError("Output directory does not exist or is not writable.") from exc


def generate(request: GenerateRequest, settings: Settings | None = None) -> dict:
    settings = settings or load_settings()
    settings.require_ready()
    directory = resolve_output_dir(request, settings)
    prepare_output_dir(directory)
    payload = {"model": request.model or settings.model, "prompt": request.prompt, "n": request.n}
    for key in ("size", "quality", "style", "background"):
        if getattr(request, key) is not None:
            payload[key] = getattr(request, key)
    response_format = request.response_format or settings.response_format
    if response_format:
        if response_format not in {"b64_json", "url"}:
            raise ImageGenError("response_format must be b64_json or url.")
        payload["response_format"] = response_format
    payload.update(request.extra_parameters)
    result = request_json(settings.generation_endpoint(), api_key=settings.api_key, payload=payload)
    items = result.get("data")
    if not isinstance(items, list) or not items or len(items) > 10:
        raise ImageGenError("Image API must return between 1 and 10 data items.")
    files = []
    try:
        for item in items:
            files.append(save_image(item, directory))
    except Exception:
        # Only roll back files created by this call; never touch existing files.
        for item in files:
            Path(item["path"]).unlink(missing_ok=True)
        raise
    return {
        "model": payload["model"],
        "count": len(files),
        "output_dir": str(directory),
        "files": files,
    }


def image_preview(path: str) -> bytes:
    """Small first-frame preview, not the full potentially 50 MiB original."""
    with Image.open(path) as picture:
        picture.thumbnail((512, 512))
        preview = picture.convert("RGBA" if "A" in picture.getbands() else "RGB")
        buffer = io.BytesIO()
        preview.save(buffer, format="PNG", optimize=True)
        return buffer.getvalue()
