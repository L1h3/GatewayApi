"""Small JSON safety helpers for API response payloads."""

from __future__ import annotations

import math
from decimal import Decimal, InvalidOperation
from typing import Any


def finite_float(value: Any, default: float = 0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return number if math.isfinite(number) else default


def finite_optional_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def json_safe_value(value: Any) -> Any:
    """Recursively remove non-finite floats before FastAPI encodes JSON."""
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Decimal):
        try:
            return float(value) if value.is_finite() else None
        except (InvalidOperation, ValueError, OverflowError):
            return None
    if isinstance(value, dict):
        return {key: json_safe_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_safe_value(item) for item in value]
    if isinstance(value, tuple):
        return [json_safe_value(item) for item in value]
    return value
