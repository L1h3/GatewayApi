import uuid
from typing import Any


def normalize_request_id(raw_request_id: str | None) -> str:
    """Return a DB-safe request id while preserving caller-provided IDs when possible."""
    value = (raw_request_id or "").strip()
    if not value:
        return str(uuid.uuid4())
    if len(value) <= 36:
        return value
    # usage_logs.request_id is varchar(36); map long IDs to a stable UUID.
    return str(uuid.uuid5(uuid.NAMESPACE_URL, value))


def get_request_id(request: Any) -> str:
    raw_request_id = None
    state = getattr(request, "state", None)
    if state is not None:
        raw_request_id = getattr(state, "request_id", None)
    if not raw_request_id:
        headers = getattr(request, "headers", None)
        if headers is not None:
            raw_request_id = headers.get("X-Request-Id")
    request_id = normalize_request_id(raw_request_id)
    if state is not None:
        state.request_id = request_id
    return request_id
