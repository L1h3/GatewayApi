"""仅向超级管理员暴露最终实际渠道的响应辅助函数。"""

from typing import Any


def attach_actual_channel_name(
    payload: dict[str, Any],
    *,
    api_key: Any,
    channel: Any | None,
) -> dict[str, Any]:
    """返回可安全暴露的副本，不修改上游原始响应。"""
    if getattr(getattr(api_key, "user", None), "role", None) != "super_admin" or not channel:
        return payload

    data = dict(payload)
    data["actual_channel_name"] = channel.name
    return data
