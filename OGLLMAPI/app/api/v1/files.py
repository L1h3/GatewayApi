"""
Files API - Proxy pass-through to upstream OpenAI-compatible provider.
"""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.auth import authenticate_api_key
from app.models.api_key import ApiKey
from app.api.v1.proxy import proxy_request

router = APIRouter(tags=["Files"])


@router.post("/files")
async def upload_file(
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Upload a file (multipart) - proxied to upstream."""
    return await proxy_request(request, "/files", db)


@router.get("/files")
async def list_files(
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """List files - proxied to upstream."""
    return await proxy_request(request, "/files", db)


@router.get("/files/{file_id}")
async def retrieve_file(
    file_id: str,
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve file info - proxied to upstream."""
    return await proxy_request(request, f"/files/{file_id}", db)


@router.delete("/files/{file_id}")
async def delete_file(
    file_id: str,
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Delete a file - proxied to upstream."""
    return await proxy_request(request, f"/files/{file_id}", db)


@router.get("/files/{file_id}/content")
async def retrieve_file_content(
    file_id: str,
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve file content - proxied to upstream."""
    return await proxy_request(request, f"/files/{file_id}/content", db)
