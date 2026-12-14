"""Bounded requests with separate policies for API credentials and image URLs."""

from __future__ import annotations

import http.client
import json
import urllib.error
import urllib.request

from .config import normalize_api_base, validate_url
from .errors import ImageGenError

MAX_RESPONSE_BYTES = 50 * 1024 * 1024
REQUEST_TIMEOUT = 900
IMAGE_REQUEST_TIMEOUT = 120


class NoApiRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never leak a Bearer key to a redirected endpoint (including downgrade).
        raise ImageGenError("API redirects are disabled. Configure the final API address directly.")


class ImageRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_url(newurl, image=True)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def request_bytes(
    url: str,
    *,
    payload: dict | None = None,
    api_key: str | None = None,
    limit: int = MAX_RESPONSE_BYTES,
    timeout: float = REQUEST_TIMEOUT,
) -> bytes:
    image_request = api_key is None
    url = validate_url(url, image=image_request)
    headers = {"Accept": "image/*" if image_request else "application/json"}
    data = None
    if api_key is not None:
        if (
            not isinstance(api_key, str)
            or not api_key.strip()
            or any((ord(char) < 32 or ord(char) == 127) for char in api_key)
        ):
            raise ImageGenError("Invalid API key.")
        headers["Authorization"] = f"Bearer {api_key}"
    if payload is not None:
        try:
            data = json.dumps(payload, allow_nan=False).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise ImageGenError("Request parameters must be valid JSON.") from exc
        if len(data) > 1024 * 1024:
            raise ImageGenError("Request parameters exceed 1 MiB.")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers)
    opener = urllib.request.build_opener(ImageRedirect() if image_request else NoApiRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            body = response.read(limit + 1)
    except urllib.error.HTTPError as exc:
        # Provider error bodies may echo secrets or prompts. Keep them off the wire/logs.
        exc.close()
        raise ImageGenError(
            f"{'Image download' if image_request else 'API request'} returned HTTP {exc.code}."
        ) from None
    except (
        urllib.error.URLError,
        OSError,
        ValueError,
        UnicodeError,
        http.client.HTTPException,
    ) as exc:
        reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
        if isinstance(reason, TimeoutError):
            action = "Image download" if image_request else "API request"
            warning = ""
            if payload is not None or image_request:
                warning = " Generation may already be billed. Do not automatically resubmit."
            raise ImageGenError(f"{action} timed out.{warning}") from None
        raise ImageGenError(
            "Network request failed. Check the address, network and TLS certificate."
        ) from None
    if len(body) > limit:
        raise ImageGenError("Response exceeds the configured size limit.")
    return body


def request_json(
    url: str,
    *,
    api_key: str,
    payload: dict | None = None,
    limit: int = MAX_RESPONSE_BYTES,
    timeout: float = REQUEST_TIMEOUT,
) -> dict:
    raw = request_bytes(url, api_key=api_key, payload=payload, limit=limit, timeout=timeout)
    try:
        result = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ImageGenError("API returned invalid JSON.") from exc
    if not isinstance(result, dict):
        raise ImageGenError("API response must be a JSON object.")
    return result


def fetch_models(api_base: str, api_key: str) -> list[str]:
    data = request_json(
        normalize_api_base(api_base) + "/models", api_key=api_key, limit=2 * 1024 * 1024, timeout=20
    )
    items = data.get("data")
    if not isinstance(items, list):
        raise ImageGenError("Model endpoint did not return a data list. Enter a model manually.")
    models = sorted(
        {
            item["id"].strip()
            for item in items
            if isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"].strip()
        }
    )
    # Don't hide models just because their names lack a guessed image keyword.
    return models[:1000]
