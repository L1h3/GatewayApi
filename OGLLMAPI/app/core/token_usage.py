from collections.abc import Mapping, Sequence
from typing import Any


def _coerce_non_negative_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        try:
            return max(0, int(float(value)))
        except (TypeError, ValueError):
            return None


def _lookup_number(data: Mapping[str, Any], paths: Sequence[Sequence[str]]) -> int | None:
    for path in paths:
        current: Any = data
        for part in path:
            if not isinstance(current, Mapping) or part not in current:
                current = None
                break
            current = current[part]
        value = _coerce_non_negative_int(current)
        if value is not None:
            return value
    return None


def _sum_cache_creation_detail(data: Mapping[str, Any]) -> int | None:
    detail = data.get("cache_creation")
    if not isinstance(detail, Mapping):
        return None
    total = 0
    found = False
    for key in (
        "input_tokens",
        "cache_creation_input_tokens",
        "ephemeral_5m_input_tokens",
        "ephemeral_1h_input_tokens",
    ):
        value = _coerce_non_negative_int(detail.get(key))
        if value is not None:
            total += value
            found = True
    return total if found else None


def normalize_token_usage(
    raw_usage: Mapping[str, Any] | None,
    previous: Mapping[str, Any] | None = None,
) -> dict[str, int]:
    """Normalize token usage fields returned by OpenAI-compatible and Claude APIs.

    Provider responses use a few shapes for prompt caching. Internally we keep
    `cache_creation_input_tokens` and `cache_read_input_tokens` so billing can
    split regular input, cache writes, and cache reads consistently.
    """

    usage = raw_usage if isinstance(raw_usage, Mapping) else {}
    prior = previous if isinstance(previous, Mapping) else {}

    raw_prompt_tokens = _lookup_number(usage, (("prompt_tokens",),))
    raw_input_tokens = _lookup_number(usage, (("input_tokens",),))
    completion_tokens = _lookup_number(usage, (
        ("completion_tokens",),
        ("output_tokens",),
    ))
    total_tokens = _lookup_number(usage, (("total_tokens",),))

    cache_creation_tokens = _lookup_number(usage, (
        ("cache_creation_input_tokens",),
        ("cache_creation_tokens",),
        ("prompt_tokens_details", "cache_creation_input_tokens"),
        ("prompt_tokens_details", "cache_creation_tokens"),
        ("input_token_details", "cache_creation_input_tokens"),
        ("input_token_details", "cache_creation_tokens"),
    ))
    if cache_creation_tokens is None:
        cache_creation_tokens = _sum_cache_creation_detail(usage)

    cache_read_tokens = _lookup_number(usage, (
        ("cache_read_input_tokens",),
        ("cache_read_tokens",),
        ("cached_tokens",),
        ("prompt_tokens_details", "cached_tokens"),
        ("prompt_tokens_details", "cache_read_input_tokens"),
        ("prompt_tokens_details", "cache_read_tokens"),
        ("input_token_details", "cached_tokens"),
        ("input_token_details", "cache_read_input_tokens"),
        ("input_token_details", "cache_read_tokens"),
    ))

    if raw_prompt_tokens is not None:
        prompt_tokens = raw_prompt_tokens
    elif raw_input_tokens is not None:
        # Anthropic 不启用 prompt caching 时不会返回 cache_* 字段；None 参与
        # 加法会抛 TypeError，导致原生响应的所有请求 500。
        prompt_tokens = raw_input_tokens + (cache_creation_tokens or 0) + (cache_read_tokens or 0)
    else:
        prompt_tokens = _coerce_non_negative_int(prior.get("prompt_tokens")) or 0
    completion_tokens = (
        completion_tokens
        if completion_tokens is not None
        else _coerce_non_negative_int(prior.get("completion_tokens")) or 0
    )
    cache_creation_tokens = (
        cache_creation_tokens
        if cache_creation_tokens is not None
        else _coerce_non_negative_int(prior.get("cache_creation_input_tokens", prior.get("cache_creation_tokens"))) or 0
    )
    cache_read_tokens = (
        cache_read_tokens
        if cache_read_tokens is not None
        else _coerce_non_negative_int(prior.get("cache_read_input_tokens", prior.get("cache_read_tokens"))) or 0
    )

    if total_tokens is None:
        total_tokens = prompt_tokens + completion_tokens

    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "cache_creation_input_tokens": cache_creation_tokens,
        "cache_read_input_tokens": cache_read_tokens,
        "cache_creation_tokens": cache_creation_tokens,
        "cache_read_tokens": cache_read_tokens,
    }
