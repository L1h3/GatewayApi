"""Mock OpenAI-compatible upstream server for billing tests."""
import json, time, uuid, asyncio
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse

app = FastAPI()

@app.post("/chat/completions")
async def chat_completions(request: Request):
    body = await request.json()
    is_stream = body.get("stream", False)
    model = body.get("model", "gpt-4o")

    # Simulate ~100ms latency
    await asyncio.sleep(0.1)

    if is_stream:
        async def generate():
            chunk_id = f"chatcmpl-{uuid.uuid4().hex[:8]}"
            # Content chunk
            chunk = {
                "id": chunk_id, "object": "chat.completion.chunk", "model": model,
                "choices": [{"index": 0, "delta": {"content": "Hello from mock!"}, "finish_reason": None}],
            }
            yield f"data: {json.dumps(chunk)}\n\n"
            # Final chunk with usage
            final = {
                "id": chunk_id, "object": "chat.completion.chunk", "model": model,
                "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 50, "completion_tokens": 100, "total_tokens": 150},
            }
            yield f"data: {json.dumps(final)}\n\n"
            yield "data: [DONE]\n\n"
        return StreamingResponse(generate(), media_type="text/event-stream")

    return {
        "id": f"chatcmpl-{uuid.uuid4().hex[:8]}",
        "object": "chat.completion",
        "model": model,
        "choices": [{"index": 0, "message": {"role": "assistant", "content": "Hello from mock!"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 50, "completion_tokens": 100, "total_tokens": 150},
    }

@app.get("/models")
async def list_models():
    return {"data": [{"id": "gpt-4o", "object": "model"}]}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=9999)
