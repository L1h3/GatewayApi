"""已发布模型的对外调用契约。

渠道模型描述的是一个供应商 SKU 如何被调用；已发布模型描述的是用户看到的
稳定 API。二者不能互相替代：同一个对外模型可以有多个渠道绑定，但这些绑定
只有在能够满足同一份公开契约时才允许参与路由。
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from app.core.channel_sku_profiles import (
    public_api_reference,
    public_contract_profile_for_upstream_profile,
    upstream_profile_supports_public_contract,
)
from app.core.model_protocols import infer_protocol_profile


def _as_dict(value: Any) -> dict[str, Any]:
    return deepcopy(value) if isinstance(value, dict) else {}


def _provider_profile(provider: Any | None, model: Any | None = None) -> str:
    if provider is None:
        return ""
    profile = getattr(provider, "protocol_profile_resolved", None) or getattr(provider, "protocol_profile", None)
    if profile:
        return str(profile).strip()
    return infer_protocol_profile(
        str(getattr(provider, "upstream_model", "") or getattr(model, "model_id", "")),
        getattr(model, "category", None),
        getattr(provider, "endpoint_type", None),
    )


def _legacy_contract_provider(model: Any) -> Any | None:
    """为未迁移的历史发布模型确定兼容来源。

    新模型必须在 PublishedModel 上保存契约。历史数据尚没有该列时，按既有
    路由顺序选择第一条有效绑定作为只读兼容值，避免数据库升级后模型突然消失。
    """
    providers = list(getattr(model, "providers", []) or [])
    if not providers:
        return None
    providers.sort(key=lambda item: (getattr(item, "priority", 0), getattr(item, "id", "")))
    return providers[0]


def contract_profile_for_model(model: Any, fallback_provider: Any | None = None) -> str:
    explicit = str(getattr(model, "contract_profile", "") or "").strip()
    if explicit:
        return public_contract_profile_for_upstream_profile(explicit)
    return public_contract_profile_for_upstream_profile(
        _provider_profile(fallback_provider or _legacy_contract_provider(model), model)
    )


def contract_version_for_model(model: Any) -> str:
    return str(getattr(model, "contract_version", "") or "v1").strip() or "v1"


def contract_fixed_parameters_for_model(model: Any, fallback_provider: Any | None = None) -> dict[str, Any]:
    configured = getattr(model, "contract_fixed_parameters", None)
    if configured is not None:
        return _as_dict(configured)
    provider = fallback_provider or _legacy_contract_provider(model)
    return _as_dict(getattr(provider, "fixed_parameters", None))


def contract_allowed_parameters_for_model(model: Any, fallback_provider: Any | None = None) -> dict[str, Any]:
    configured = getattr(model, "contract_allowed_parameters", None)
    if configured is not None:
        return _as_dict(configured)
    provider = fallback_provider or _legacy_contract_provider(model)
    return _as_dict(getattr(provider, "allowed_parameters", None))


def public_parameter_contract(model: Any, fallback_provider: Any | None = None) -> dict[str, Any]:
    """构建可公开的契约，不包含渠道、上游模型和路由顺序。"""
    profile = contract_profile_for_model(model, fallback_provider)
    reference = public_api_reference(profile)
    contract = {
        "profile": profile or None,
        "version": contract_version_for_model(model),
        "request_style": (reference or {}).get("public_request_style", "responses_envelope"),
        "fixed_parameters": contract_fixed_parameters_for_model(model, fallback_provider),
        "allowed_parameters": contract_allowed_parameters_for_model(model, fallback_provider),
        "fixed_parameter_conflict": "error",
    }
    if reference:
        contract["api_reference"] = reference
    return contract


def provider_matches_public_contract(model: Any, provider: Any) -> bool:
    """判断一个渠道绑定能否安全承接这个已发布模型。

    规范为空的通用历史模型继续兼容原路由；媒体等模型则必须有兼容的上游
    适配方式，且固定规格和可调参数完全一致。保守拒绝比在故障切换时悄悄
    改语义或亏损更安全。
    """
    explicit_contract = (
        getattr(model, "contract_profile", None) is not None
        or getattr(model, "contract_fixed_parameters", None) is not None
        or getattr(model, "contract_allowed_parameters", None) is not None
    )
    # 历史模型尚未保存发布层契约时，维持原路由行为；后台下一次保存/新增
    # 绑定会写入快照。避免迁移当天因 ORM 未预加载旧 providers 而误筛渠道。
    if not explicit_contract:
        return True

    expected_profile = contract_profile_for_model(model, provider)
    provider_profile = _provider_profile(provider, model)
    if not upstream_profile_supports_public_contract(expected_profile, provider_profile):
        return False

    expected_fixed = contract_fixed_parameters_for_model(model, provider)
    expected_allowed = contract_allowed_parameters_for_model(model, provider)
    actual_fixed = _as_dict(getattr(provider, "fixed_parameters", None))
    actual_allowed = _as_dict(getattr(provider, "allowed_parameters", None))

    # 通用对话档案的固定参数由平台在调用上游时统一覆写
    # （ProviderAdapter._apply_contract_fixed_params），绑定无需预置相同值；
    # 但绑定自身若声明了与契约冲突的固定值，仍视为不满足契约。
    # 媒体等规格敏感档案保持严格相等，防止同名模型切换后语义变化。
    if provider_profile in ("openai_chat", ""):
        for name, value in actual_fixed.items():
            if name in expected_fixed and expected_fixed[name] != value:
                return False
        expected_fixed = {}
        actual_fixed = {}

    if expected_fixed != actual_fixed:
        return False
    if expected_allowed != actual_allowed:
        return False
    return True


def normalize_public_request(body: dict[str, Any], model: Any) -> dict[str, Any]:
    """把公开的模型原生请求归一为内部 Responses 包装。

    对 Vidu 这类原生能力，文档对外提供 ``prompt``、``images``、``duration``
    等可读字段。内部适配器仍消费统一的 input/parameters，因此这里完成一次
    无损转换。已经使用旧 ``input``/``parameters`` 包装的调用保持兼容。
    """
    profile = contract_profile_for_model(model)
    reference = public_api_reference(profile) or {}
    if reference.get("public_request_style") != "model_native":
        return deepcopy(body)
    if "input" in body or "parameters" in body:
        return deepcopy(body)

    normalized = deepcopy(body)
    prompt = normalized.pop("prompt", None)
    images = normalized.pop("images", None)
    if images is None:
        images = normalized.pop("reference_images", None)

    parameters = _as_dict(normalized.pop("parameters", None))
    reserved = {"model", "stream", "metadata", "background", "store"}
    for name in list(normalized):
        if name in reserved:
            continue
        parameters[name] = normalized.pop(name)

    input_items: list[dict[str, Any]] = []
    if prompt not in (None, ""):
        input_items.append({"type": "text", "text": prompt})
    if isinstance(images, (str, dict)):
        images = [images]
    if isinstance(images, list):
        for image in images:
            value = image.get("url") if isinstance(image, dict) else image
            if value not in (None, ""):
                input_items.append({"type": "input_image", "image_url": value})

    normalized["input"] = input_items
    normalized["parameters"] = parameters
    return normalized
