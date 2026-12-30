from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.auth import authenticate_api_key
from app.core.model_access import resolve_visibility
from app.core.router import ChannelRouter
from app.models.api_key import ApiKey

router = APIRouter()


def _models_allowed_for_api_key(models: list[dict], api_key: ApiKey) -> list[dict]:
    """按 API Key 的模型白名单过滤公开目录。"""
    if not api_key.allowed_models:
        return models
    allowed = api_key.allowed_models
    if isinstance(allowed, dict):
        allowed = allowed.get("models", [])
    if not isinstance(allowed, (list, tuple, set)):
        return []
    allowed_ids = {str(model_id) for model_id in allowed if model_id}
    return [model for model in models if model["id"] in allowed_ids]


def _models_visible_to_org(models: list[dict], api_key: ApiKey) -> list[dict]:
    """按组织模型可见性策略过滤公开目录（管理员/无组织用户不限制）"""
    visible = resolve_visibility(api_key.user, getattr(api_key, "organization", None))
    if visible is None:
        return models
    return [model for model in models if model["id"] in visible]


@router.get("/models")
async def list_models(
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """列出当前 API Key 可调用的模型及其公开调用契约。

    ``capabilities.parameter_contract`` 只包含用户接入需要的固定规格、可调
    参数和冲突行为；不会暴露供应商、渠道 SKU、上游模型名或路由顺序。
    """
    models = await ChannelRouter.get_available_models(db)
    return {"object": "list", "data": _models_visible_to_org(_models_allowed_for_api_key(models, api_key), api_key)}


@router.get("/models/{model_id:path}")
async def get_model(
    model_id: str,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """获取单个模型详情与公开调用契约（OpenAI 兼容格式）。"""
    models = await ChannelRouter.get_available_models(db)
    model = next((m for m in _models_visible_to_org(_models_allowed_for_api_key(models, api_key), api_key) if m["id"] == model_id), None)
    if not model:
        return JSONResponse(
            status_code=404,
            content={
                "error": {
                    "message": f"The model '{model_id}' does not exist",
                    "type": "invalid_request_error",
                    "param": "model",
                    "code": "model_not_found",
                }
            },
        )
    return model
