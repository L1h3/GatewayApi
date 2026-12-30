"""Helpers for building upstream provider headers."""

from typing import Any


def _clean_secret(value: Any) -> str:
    return str(value or "").strip()


def bearer_auth_headers(api_key: Any, *, content_type: str | None = "application/json") -> dict[str, str]:
    """Build OpenAI-compatible headers, omitting Authorization when the key is blank."""
    headers: dict[str, str] = {}
    token = _clean_secret(api_key)
    if token:
        headers["Authorization"] = token if token.lower().startswith("bearer ") else f"Bearer {token}"
    if content_type:
        headers["Content-Type"] = content_type
    return headers


def api_key_headers(
    header_name: str,
    api_key: Any,
    *,
    content_type: str | None = "application/json",
) -> dict[str, str]:
    """Build API-key style headers, omitting the key header when the key is blank."""
    headers: dict[str, str] = {}
    token = _clean_secret(api_key)
    if token:
        headers[header_name] = token
    if content_type:
        headers["Content-Type"] = content_type
    return headers
