import json

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.agent import StreamingToolLineFilter, run_agent_stream, strip_tool_call_lines
from app.auth import get_current_user
from app.models import User
from app.schemas import ChatRequest

router = APIRouter(prefix="/api", tags=["chat"])


@router.post("/chat")
async def chat_stream(payload: ChatRequest, user: User = Depends(get_current_user)):
    """Stream Genie agent replies, visible tool calls, and live cart updates via SSE."""

    async def event_gen():
        line_filter = StreamingToolLineFilter()
        try:
            async for event in run_agent_stream(user, payload.message, payload.history):
                evt_type = event.get("type")
                if evt_type in ("assistant_message", "assistant_delta", "text_delta"):
                    raw_chunk = event.get("content")
                    if raw_chunk is None:
                        raw_chunk = event.get("delta") or ""
                    cleaned = line_filter.feed(str(raw_chunk))
                    if cleaned:
                        out_event = {**event}
                        if "content" in event or "delta" not in event:
                            out_event["content"] = cleaned
                        else:
                            out_event["delta"] = cleaned
                        yield f"data: {json.dumps(out_event, ensure_ascii=False, default=str)}\n\n"
                    continue
                if evt_type == "done":
                    flushed = line_filter.flush().strip()
                    if flushed:
                        msg_evt = {"type": "assistant_message", "content": flushed}
                        yield f"data: {json.dumps(msg_evt, ensure_ascii=False, default=str)}\n\n"
                    if "reply" in event and isinstance(event["reply"], str):
                        event = {**event, "reply": strip_tool_call_lines(event["reply"])}
                yield f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"

            flushed = line_filter.flush().strip()
            if flushed:
                msg_evt = {"type": "assistant_message", "content": flushed}
                yield f"data: {json.dumps(msg_evt, ensure_ascii=False, default=str)}\n\n"
        except Exception as exc:
            err = {"type": "error", "error": str(exc)}
            yield f"data: {json.dumps(err, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
