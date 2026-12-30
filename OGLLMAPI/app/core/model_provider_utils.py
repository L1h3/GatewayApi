"""Helpers for safely reading model-provider relationships.

Admin and public model-list endpoints should be resilient to legacy or orphaned
bindings. A single bad ``model_providers`` row must not turn shared model
catalog APIs into HTTP 500 responses.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import inspect as sqlalchemy_inspect
from sqlalchemy.exc import NoInspectionAvailable


def loaded_relationship(obj: Any, name: str) -> Any | None:
    """Return a relationship only when it can be read without lazy IO."""
    if obj is None:
        return None

    try:
        state = sqlalchemy_inspect(obj)
    except NoInspectionAvailable:
        state = None
    except Exception:
        state = None

    if state is not None and name in getattr(state, "unloaded", set()):
        return None

    try:
        return getattr(obj, name, None)
    except Exception:
        return None


def loaded_channel(provider: Any) -> Any | None:
    return loaded_relationship(provider, "channel")


def loaded_channel_model(provider: Any) -> Any | None:
    return loaded_relationship(provider, "channel_model")


def loaded_channel_models(channel: Any) -> list[Any]:
    models = loaded_relationship(channel, "models")
    return list(models or [])


def provider_has_active_channel(provider: Any) -> bool:
    channel = loaded_channel(provider)
    return bool(
        getattr(provider, "is_active", False)
        and channel is not None
        and getattr(channel, "is_active", False)
    )


def provider_has_usable_channel(provider: Any) -> bool:
    channel = loaded_channel(provider)
    return bool(
        provider_has_active_channel(provider)
        and getattr(channel, "status", None) != "down"
    )


def provider_route_key(provider: Any) -> tuple:
    channel = loaded_channel(provider)
    return (
        int(getattr(provider, "priority", 0) or 0),
        -int(getattr(channel, "priority", 0) or 0),
        -int(getattr(channel, "weight", 0) or 0),
        str(getattr(channel, "name", "") or ""),
        str(getattr(provider, "upstream_model", "") or ""),
        str(getattr(provider, "id", "") or ""),
    )


def apply_sku_fixed_parameters(body: dict, channel_model: Any) -> None:
    """渠道 SKU 固定参数合并进 OpenAI 兼容请求体：服务端配置优先于客户端。

    值为 null 表示强制移除该参数——用于思考型模型 SKU 屏蔽客户端设置的低
    max_tokens（思考 token 与正文共享预算，低值会造成"流式正常结束但正文
    为空"的静默失败；实测 thinking low 档位也无法保证思考预算小于低
    max_tokens，只有不透传该参数才能根治）。
    """
    fixed = getattr(channel_model, "fixed_parameters", None)
    if not isinstance(fixed, dict) or not fixed:
        return
    for key, value in fixed.items():
        if value is None:
            body.pop(key, None)
        else:
            body[key] = value
