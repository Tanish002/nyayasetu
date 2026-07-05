"""Chat endpoint — streams orchestration progress + result over SSE.

The orchestrator/agents are synchronous (PydanticAI run_sync + sync SQLAlchemy),
so we run each turn in a worker thread and forward its events to the SSE stream,
keeping the event loop unblocked.
"""

from __future__ import annotations

import json

from fastapi import APIRouter
from sse_starlette.sse import EventSourceResponse
from starlette.concurrency import run_in_threadpool

from app.db.session import SessionLocal
from app.schemas.api import ChatRequest
from app.services import conversation as convo_svc
from app.services.chat import process_turn

router = APIRouter(prefix="/api", tags=["chat"])


def _run_turn(conversation_id: int, message: str) -> list[dict]:
    # One session per turn; collect events (turn latency is dominated by the LLM,
    # so materializing events then streaming them is fine for the MVP). Any failure
    # becomes a client-visible error event rather than a dropped stream.
    with SessionLocal() as session:
        try:
            return list(process_turn(session, conversation_id, message))
        except Exception as exc:  # noqa: BLE001
            return [{"event": "error", "data": {"detail": f"{type(exc).__name__}: {exc}"}}]


@router.post("/chat")
async def chat(req: ChatRequest):
    # Ensure a conversation exists (create lazily on first message).
    if req.conversation_id is None:
        with SessionLocal() as session:
            title = req.message[:60] + ("…" if len(req.message) > 60 else "")
            convo = convo_svc.create_conversation(session, title=title or "New conversation")
            conversation_id = convo.id
    else:
        conversation_id = req.conversation_id

    async def event_stream():
        # Emit the conversation id up front so the client can attach subsequent turns.
        yield {"event": "conversation", "data": json.dumps({"conversation_id": conversation_id})}
        events = await run_in_threadpool(_run_turn, conversation_id, req.message)
        for evt in events:
            yield {"event": evt["event"], "data": json.dumps(evt["data"])}

    return EventSourceResponse(event_stream())
