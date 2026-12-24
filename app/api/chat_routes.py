import json

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.agent import run_agent_stream
from app.auth import get_current_user
from app.models import User
from app.schemas import ChatRequest

router = APIRouter(prefix="/api", tags=["chat"])


@router.post("/chat")
async def chat_stream(payload: ChatRequest, user: User = Depends(get_current_user)):
    """Stream Genie agent replies, visible tool calls, and live cart updates via SSE."""

    async def event_gen():
        try:
            async for event in run_agent_stream(user, payload.message, payload.history):
                yield f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"
        except Exception as exc:
            err = {"type": "error", "error": str(exc)}
            yield f"data: {json.dumps(err, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
