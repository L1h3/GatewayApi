"""
Assistants API - Proxy pass-through to upstream OpenAI-compatible provider.

All endpoints forward the OpenAI-Beta: assistants=v2 header automatically.
"""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.auth import authenticate_api_key
from app.models.api_key import ApiKey
from app.api.v1.proxy import proxy_request, proxy_request_stream

router = APIRouter(tags=["Assistants"])

_BETA_HEADER = {"OpenAI-Beta": "assistants=v2"}


# ── Assistants ──────────────────────────────────────────────

@router.post("/assistants")
async def create_assistant(
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Create an assistant - proxied to upstream."""
    return await proxy_request(request, "/assistants", db, extra_headers=_BETA_HEADER)


@router.get("/assistants")
async def list_assistants(
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """List assistants - proxied to upstream."""
    return await proxy_request(request, "/assistants", db, extra_headers=_BETA_HEADER)


@router.get("/assistants/{assistant_id}")
async def retrieve_assistant(
    assistant_id: str,
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve an assistant - proxied to upstream."""
    return await proxy_request(request, f"/assistants/{assistant_id}", db, extra_headers=_BETA_HEADER)


@router.post("/assistants/{assistant_id}")
async def modify_assistant(
    assistant_id: str,
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Modify an assistant - proxied to upstream."""
    return await proxy_request(request, f"/assistants/{assistant_id}", db, extra_headers=_BETA_HEADER)


@router.delete("/assistants/{assistant_id}")
async def delete_assistant(
    assistant_id: str,
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Delete an assistant - proxied to upstream."""
    return await proxy_request(request, f"/assistants/{assistant_id}", db, extra_headers=_BETA_HEADER)


# ── Threads ─────────────────────────────────────────────────

@router.post("/threads")
async def create_thread(
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Create a thread - proxied to upstream."""
    return await proxy_request(request, "/threads", db, extra_headers=_BETA_HEADER)


@router.get("/threads/{thread_id}")
async def retrieve_thread(
    thread_id: str,
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve a thread - proxied to upstream."""
    return await proxy_request(request, f"/threads/{thread_id}", db, extra_headers=_BETA_HEADER)


@router.post("/threads/{thread_id}")
async def modify_thread(
    thread_id: str,
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Modify a thread - proxied to upstream."""
    return await proxy_request(request, f"/threads/{thread_id}", db, extra_headers=_BETA_HEADER)


@router.delete("/threads/{thread_id}")
async def delete_thread(
    thread_id: str,
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Delete a thread - proxied to upstream."""
    return await proxy_request(request, f"/threads/{thread_id}", db, extra_headers=_BETA_HEADER)


# ── Messages ────────────────────────────────────────────────

@router.post("/threads/{thread_id}/messages")
async def create_message(
    thread_id: str,
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Create a message - proxied to upstream."""
    return await proxy_request(request, f"/threads/{thread_id}/messages", db, extra_headers=_BETA_HEADER)


@router.get("/threads/{thread_id}/messages")
async def list_messages(
    thread_id: str,
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """List messages - proxied to upstream."""
    return await proxy_request(request, f"/threads/{thread_id}/messages", db, extra_headers=_BETA_HEADER)


# ── Runs ────────────────────────────────────────────────────

@router.post("/threads/{thread_id}/runs")
async def create_run(
    thread_id: str,
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Create a run - proxied to upstream. Supports streaming via SSE."""
    # Check if the request wants streaming
    try:
        body = await request.body()
        import json
        data = json.loads(body) if body else {}
        if data.get("stream", False):
            return await proxy_request_stream(
                request, f"/threads/{thread_id}/runs", db, extra_headers=_BETA_HEADER
            )
    except (json.JSONDecodeError, UnicodeDecodeError):
        pass

    return await proxy_request(request, f"/threads/{thread_id}/runs", db, extra_headers=_BETA_HEADER)


@router.get("/threads/{thread_id}/runs")
async def list_runs(
    thread_id: str,
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """List runs - proxied to upstream."""
    return await proxy_request(request, f"/threads/{thread_id}/runs", db, extra_headers=_BETA_HEADER)


@router.get("/threads/{thread_id}/runs/{run_id}")
async def retrieve_run(
    thread_id: str,
    run_id: str,
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve a run - proxied to upstream."""
    return await proxy_request(
        request, f"/threads/{thread_id}/runs/{run_id}", db, extra_headers=_BETA_HEADER
    )


@router.post("/threads/{thread_id}/runs/{run_id}/cancel")
async def cancel_run(
    thread_id: str,
    run_id: str,
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Cancel a run - proxied to upstream."""
    return await proxy_request(
        request, f"/threads/{thread_id}/runs/{run_id}/cancel", db, extra_headers=_BETA_HEADER
    )


@router.post("/threads/{thread_id}/runs/{run_id}/submit_tool_outputs")
async def submit_tool_outputs(
    thread_id: str,
    run_id: str,
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Submit tool outputs - proxied to upstream. Supports streaming via SSE."""
    try:
        body = await request.body()
        import json
        data = json.loads(body) if body else {}
        if data.get("stream", False):
            return await proxy_request_stream(
                request, f"/threads/{thread_id}/runs/{run_id}/submit_tool_outputs",
                db, extra_headers=_BETA_HEADER,
            )
    except (json.JSONDecodeError, UnicodeDecodeError):
        pass

    return await proxy_request(
        request, f"/threads/{thread_id}/runs/{run_id}/submit_tool_outputs",
        db, extra_headers=_BETA_HEADER,
    )
