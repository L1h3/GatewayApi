"""渠道 SKU 的固定参数与用户参数约束。

渠道配置可以把一个上游模型拆成多个可售 SKU。这里仅处理安全的参数
归一化和校验，不承担请求体格式转换；格式转换仍属于供应商适配器职责。
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from app.core.channel_sku_profiles import restricted_parameter_reasons


class SKUParameterError(ValueError):
    """用户请求与渠道 SKU 规格不一致。"""


def _as_dict(value: Any) -> dict:
    return dict(value) if isinstance(value, dict) else {}


def _values_equal(left: Any, right: Any) -> bool:
    """兼容数字型 JSON 参数的等价比较，其他参数严格比较。"""
    if left == right:
        return True
    try:
        return float(left) == float(right)
    except (TypeError, ValueError):
        return False


def _number(value: Any, *, name: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise SKUParameterError(f"参数 {name} 必须是数字") from exc


def _normalize_number(value: float) -> int | float:
    return int(value) if value.is_integer() else value


def _validate_allowed_parameter(name: str, value: Any, rule: dict) -> Any:
    """验证当前 SKU 显式允许的一个用户参数。"""
    if not isinstance(rule, dict):
        return value

    choices = rule.get("choices")
    if isinstance(choices, list) and choices and value not in choices:
        allowed = "、".join(str(item) for item in choices)
        raise SKUParameterError(f"参数 {name} 仅支持：{allowed}")

    numeric_keys = {"min", "max", "step"}
    if not numeric_keys.intersection(rule):
        return value

    numeric_value = _number(value, name=name)
    minimum = rule.get("min")
    maximum = rule.get("max")
    if minimum is not None and numeric_value < _number(minimum, name=f"{name} 最小值"):
        raise SKUParameterError(f"参数 {name} 不能小于 {minimum}")
    if maximum is not None and numeric_value > _number(maximum, name=f"{name} 最大值"):
        raise SKUParameterError(f"参数 {name} 不能大于 {maximum}")

    step = rule.get("step")
    if step not in (None, "", 0, 0.0):
        base = _number(minimum, name=f"{name} 最小值") if minimum is not None else 0.0
        step_value = _number(step, name=f"{name} 步长")
        if step_value <= 0:
            raise SKUParameterError(f"参数 {name} 的步长必须大于 0")
        offset = (numeric_value - base) / step_value
        if abs(offset - round(offset)) > 1e-9:
            raise SKUParameterError(f"参数 {name} 必须以 {step} 为步长")
    return _normalize_number(numeric_value)


def normalize_sku_request(body: dict, channel_model) -> dict:
    """将 SKU 固定参数写入请求并校验显式开放的用户参数。

    返回一个新请求体，避免路由重试时污染原始请求。固定参数若由用户传入且
    值不一致会明确报错；同值传入允许通过。允许参数的默认值会在服务端补齐，
    以确保计费和实际提交使用完全一致的参数。
    """
    fixed = _as_dict(getattr(channel_model, "fixed_parameters", None))
    allowed = _as_dict(getattr(channel_model, "allowed_parameters", None))
    profile = (
        getattr(channel_model, "protocol_profile_resolved", None)
        or getattr(channel_model, "protocol_profile", None)
    )
    restricted_parameters = restricted_parameter_reasons(profile)
    if not fixed and not allowed and not restricted_parameters:
        return body

    normalized = deepcopy(body)
    parameters = _as_dict(normalized.get("parameters"))
    normalized["parameters"] = parameters

    # 只从这两个位置读取规格参数；model 始终由路由绑定解析，绝不接受用户
    # 通过请求中的 model 覆盖上游模型。
    for name, fixed_value in fixed.items():
        user_value = parameters.get(name, normalized.get(name))
        if user_value is not None and not _values_equal(user_value, fixed_value):
            raise SKUParameterError(
                f"模型 {getattr(channel_model, 'model_name', '')} 的参数 {name} 已固定为 {fixed_value}"
            )
        parameters[name] = fixed_value
        normalized.pop(name, None)

    # 价格敏感字段不能在未配置 SKU 成本的情况下自由透传；平台任务契约没有
    # 提供的字段也必须在这里拦截，不能依赖上游偶然接受请求。
    for name, restriction in restricted_parameters.items():
        if restriction["restriction"] == "platform" and name in fixed:
            raise SKUParameterError(
                f"模型 {getattr(channel_model, 'model_name', '')} 的 SKU 配置包含平台不支持的参数 {name}"
            )
        if name in fixed:
            continue
        user_value = parameters.get(name, normalized.get(name))
        if user_value is not None:
            reason = restriction["description"]
            if restriction["restriction"] == "platform":
                raise SKUParameterError(
                    f"模型 {getattr(channel_model, 'model_name', '')} 的参数 {name} 当前不受平台任务接口支持：{reason}"
                )
            raise SKUParameterError(
                f"模型 {getattr(channel_model, 'model_name', '')} 的参数 {name} 需要单独 SKU 和成本配置，当前不可传入：{reason}"
            )

    for name, raw_rule in allowed.items():
        rule = _as_dict(raw_rule)
        value = parameters.get(name, normalized.get(name))
        if value is None:
            if "default" not in rule:
                continue
            value = rule["default"]
        parameters[name] = _validate_allowed_parameter(name, value, rule)
        normalized.pop(name, None)

    return normalized
