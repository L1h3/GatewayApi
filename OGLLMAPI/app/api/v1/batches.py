"""
Batch API - Proxy pass-through to upstream OpenAI-compatible provider.
"""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.auth import authenticate_api_key
from app.models.api_key import ApiKey
from app.api.v1.proxy import proxy_request

router = APIRouter(tags=["Batches"])


@router.post("/batches")
async def create_batch(
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Create a batch - proxied to upstream."""
    return await proxy_request(request, "/batches", db)


@router.get("/batches/{batch_id}")
async def retrieve_batch(
    batch_id: str,
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve a batch - proxied to upstream."""
    return await proxy_request(request, f"/batches/{batch_id}", db)


@router.get("/batches")
async def list_batches(
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """List batches - proxied to upstream."""
    return await proxy_request(request, "/batches", db)


@router.post("/batches/{batch_id}/cancel")
async def cancel_batch(
    batch_id: str,
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Cancel a batch - proxied to upstream."""
    return await proxy_request(request, f"/batches/{batch_id}/cancel", db)
