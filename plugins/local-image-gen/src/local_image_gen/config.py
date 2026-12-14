"""Client-independent settings. Read fresh on each call; never mutate process env."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path

from platformdirs import user_config_path

from .errors import ImageGenError

DEFAULT_MODEL = "gpt-image-2.6-sunburst"
_DEFAULT_DIR = os.path.join("~", "Dimen", "DimenMedia")
_OLD_PICTURES_DIR = os.path.join("~", "Pictures")
KEYS = {
    "IMAGE_API_BASE",
    "IMAGE_API_KEY",
    "IMAGE_API_ENDPOINT",
    "IMAGE_MODEL",
    "IMAGE_OUTPUT_DIR",
    "IMAGE_RESPONSE_FORMAT",
}


def default_output_dir() -> str:
    """Resolve the active user's home at call time, including in isolated clients."""
    return os.path.expanduser(_DEFAULT_DIR)


def settings_path() -> Path:
    directory = os.environ.get("IMAGE_CONFIG_DIR")
    root = (
        Path(directory).expanduser()
        if directory
        else user_config_path("local-image-gen", appauthor=False)
    )
    return root.resolve() / "settings.json"


def _read_json(path: Path) -> dict[str, str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise ImageGenError("Cannot read settings JSON. Repair it or use the setup page.") from exc
    if not isinstance(data, dict):
        raise ImageGenError("Settings must be a JSON object.")
    return {k: v.strip() for k, v in data.items() if k in KEYS and isinstance(v, str)}


def _read_env(path: Path) -> dict[str, str]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeError) as exc:
        raise ImageGenError("Cannot read legacy configuration.") from exc
    result = {}
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key in KEYS:
            result[key] = value
        elif key == "ORIGIN_API_KEY":
            result.setdefault("IMAGE_API_KEY", value)
    return result


def saved_settings() -> tuple[dict[str, str], str]:
    """New config wins. Legacy files are read-only fallbacks, not silently rewritten."""
    path = settings_path()
    if path.exists():
        return _read_json(path), str(path)
    home = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))).expanduser()
    candidates = []
    if os.environ.get("IMAGE_CONFIG_FILE"):
        candidates.append(Path(os.environ["IMAGE_CONFIG_FILE"]).expanduser())
    candidates.extend(
        [
            home / "local-image-gen.json",
            home / "local-image-gen.env",
            Path.home() / ".config/local-image-gen/.env",
        ]
    )
    result: dict[str, str] = {}
    sources = []
    for candidate in candidates:
        if not candidate.is_file():
            continue
        data = _read_json(candidate) if candidate.suffix == ".json" else _read_env(candidate)
        sources.append(str(candidate))
        for key, value in data.items():
            result.setdefault(key, value)
    return result, ", ".join(sources) if sources else "not configured"


def validate_url(value: str, *, image: bool = False) -> str:
    """Reject local-file schemes and credentials; allow HTTP only on loopback."""
    if not isinstance(value, str):
        raise ImageGenError("Use a complete HTTP(S) URL without credentials or fragments.")
    # Strip ordinary spaces for backwards compatibility, but inspect the raw
    # value first so a trailing newline/tab cannot be silently normalized into
    # an otherwise valid URL.
    if any((ord(char) < 32 or ord(char) == 127) and char != " " for char in value):
        raise ImageGenError("Use a complete HTTP(S) URL without credentials or fragments.")
    value = value.strip()
    if any(char.isspace() for char in value):
        raise ImageGenError("Use a complete HTTP(S) URL without credentials or fragments.")
    if "#" in value:
        raise ImageGenError("Use a complete HTTP(S) URL without credentials or fragments.")
    try:
        parsed = urllib.parse.urlsplit(value)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise ImageGenError("Invalid URL.") from exc
    if (
        parsed.scheme not in {"http", "https"}
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
    ):
        raise ImageGenError("Use a complete HTTP(S) URL without credentials or fragments.")
    if port is not None and not 1 <= port <= 65535:
        raise ImageGenError("Invalid URL port.")
    if parsed.scheme == "http" and hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ImageGenError("Non-loopback URLs must use HTTPS.")
    if not image and ("?" in value or parsed.query):
        raise ImageGenError("API URLs must not contain query parameters.")
    return value if image else value.rstrip("/")


def normalize_api_base(value: str) -> str:
    """Accept a standard generation URL pasted into the base URL field."""
    return validate_url(value).removesuffix("/images/generations")


def same_provider(saved: dict[str, str], base: str, endpoint: str) -> bool:
    """Don't reuse a file credential when an override redirects its destination."""
    original_base = saved.get("IMAGE_API_BASE", "")
    original_endpoint = saved.get("IMAGE_API_ENDPOINT", "")
    if (base, endpoint) == (original_base, original_endpoint):
        return True
    try:
        previous = {validate_url(original_endpoint)} if original_endpoint else set()
        if original_base:
            previous.add(normalize_api_base(original_base) + "/images/generations")
        if base and (
            not original_base or normalize_api_base(base) != normalize_api_base(original_base)
        ):
            return False
        return not endpoint or validate_url(endpoint) in previous
    except ImageGenError:
        return False


@dataclass(frozen=True)
class Settings:
    api_base: str = ""
    api_key: str = field(default="", repr=False)
    model: str = DEFAULT_MODEL
    endpoint: str = ""
    output_dir: str = ""
    response_format: str = ""
    source: str = ""

    def generation_endpoint(self) -> str:
        if self.endpoint:
            return validate_url(self.endpoint)
        if not self.api_base:
            raise ImageGenError("Image API is not configured. Use configure_image_api first.")
        return normalize_api_base(self.api_base) + "/images/generations"

    def require_ready(self) -> None:
        self.generation_endpoint()
        if not isinstance(self.api_key, str) or not self.api_key.strip():
            raise ImageGenError(
                "API key is missing. Use configure_image_api; do not paste keys in chat."
            )
        if any((ord(char) < 32 or ord(char) == 127) for char in self.api_key):
            raise ImageGenError("Invalid API key.")


def load_settings() -> Settings:
    saved, source = saved_settings()

    def value(name: str, default: str = "") -> str:
        return os.environ.get(name, saved.get(name, default)).strip()

    base = value("IMAGE_API_BASE")
    endpoint = value("IMAGE_API_ENDPOINT")
    key = os.environ.get("IMAGE_API_KEY", os.environ.get("ORIGIN_API_KEY"))
    if key is None:
        key = saved.get("IMAGE_API_KEY", "") if same_provider(saved, base, endpoint) else ""
    output_dir = value("IMAGE_OUTPUT_DIR")
    # Older setup forms persisted the prefilled default. Do not rewrite the file
    # or substitute similarly named custom paths and explicit environment overrides.
    if output_dir and "IMAGE_OUTPUT_DIR" not in os.environ:
        parent, folder = os.path.split(output_dir)
        if folder in ("DimenMedia", "LocalImageGen") and (
            parent == _OLD_PICTURES_DIR or parent == os.path.expanduser(_OLD_PICTURES_DIR)
        ):
            output_dir = ""
    return Settings(
        api_base=base,
        api_key=key.strip(),
        model=value("IMAGE_MODEL", DEFAULT_MODEL) or DEFAULT_MODEL,
        endpoint=endpoint,
        output_dir=output_dir or default_output_dir(),
        response_format=value("IMAGE_RESPONSE_FORMAT"),
        source=source,
    )


def atomic_write(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=path.parent, prefix=".local-image-gen-", delete=False
        ) as f:
            temporary = Path(f.name)
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        if sys.platform != "win32":
            temporary.chmod(0o600)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def save_settings(api_base: str, api_key: str | None, model: str, output_dir: str = "") -> None:
    """Save settings, preserving a persisted key when *api_key* is ``None``.

    ``None`` is used by the setup page when the effective key comes from an
    environment variable. It prevents an environment-only secret from being
    copied into the settings file while still allowing other fields to change.
    """

    base = normalize_api_base(api_base)
    if not isinstance(model, str) or not model.strip():
        raise ImageGenError("API key and model are required.")
    payload = {"IMAGE_API_BASE": base, "IMAGE_MODEL": model.strip()}
    if api_key is None:
        try:
            saved, _ = saved_settings()
        except ImageGenError:
            saved = {}
        persisted_key = saved.get("IMAGE_API_KEY", "").strip()
        if persisted_key and same_provider(saved, base, ""):
            if any((ord(char) < 32 or ord(char) == 127) for char in persisted_key):
                raise ImageGenError("Invalid API key.")
            payload["IMAGE_API_KEY"] = persisted_key
    else:
        if not isinstance(api_key, str) or not api_key.strip():
            raise ImageGenError("API key and model are required.")
        if any((ord(char) < 32 or ord(char) == 127) for char in api_key):
            raise ImageGenError("Invalid API key.")
        payload["IMAGE_API_KEY"] = api_key.strip()
    if not isinstance(output_dir, str):
        raise ImageGenError("Output directory must be a valid absolute path or start with ~.")
    if output_dir.strip():
        if any((ord(char) < 32 or ord(char) == 127) for char in output_dir):
            raise ImageGenError("Output directory must be a valid absolute path or start with ~.")
        try:
            path = Path(output_dir).expanduser()
        except (RuntimeError, ValueError) as exc:
            raise ImageGenError(
                "Output directory must be a valid absolute path or start with ~."
            ) from exc
        if not path.is_absolute():
            raise ImageGenError("Output directory must be absolute or start with ~.")
        payload["IMAGE_OUTPUT_DIR"] = str(path)
    atomic_write(
        settings_path(), (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode()
    )


def config_status() -> dict:
    config = load_settings()
    try:
        config.require_ready()
        ready, message = True, "Configured."
    except ImageGenError as exc:
        ready, message = False, str(exc)
    # Do not return key values or arbitrary provider responses.
    return {
        "configured": ready,
        "message": message,
        "model": config.model,
        "settings_file": str(settings_path()),
        "settings_source": config.source,
        "output_dir": config.output_dir,
        "environment_overrides": sorted(k for k in KEYS | {"ORIGIN_API_KEY"} if k in os.environ),
    }
