"""Chat endpoint — streams orchestration progress + a live answer over SSE."""

from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Header
from sse_starlette.sse import EventSourceResponse

from app.db.session import SessionLocal
from app.schemas.api import ChatRequest
from app.services import conversation as convo_svc
from app.services.chat import stream_turn

router = APIRouter(prefix="/api", tags=["chat"])

ClientId = Annotated[str, Header(alias="X-Client-Id")]


@router.post("/chat")
async def chat(req: ChatRequest, client_id: ClientId = "anon"):
    # Create the conversation lazily on the first message (scoped to this client).
    if req.conversation_id is None:
        with SessionLocal() as session:
            title = req.message[:60] + ("…" if len(req.message) > 60 else "")
            convo = convo_svc.create_conversation(
                session, user_id=client_id, title=title or "New conversation"
            )
            conversation_id = convo.id
    else:
        conversation_id = req.conversation_id

    async def event_stream():
        yield {"event": "conversation", "data": json.dumps({"conversation_id": conversation_id})}
        try:
            async for event_type, payload in stream_turn(conversation_id, client_id, req.message):
                yield {"event": event_type, "data": json.dumps(payload)}
        except Exception as exc:  # noqa: BLE001 — surface as a client-visible error
            yield {"event": "error", "data": json.dumps({"detail": f"{type(exc).__name__}: {exc}"})}

    # ping every 3s so the connection never goes silent during gaps (retrieval +
    # the model's time-to-first-token), which otherwise let proxies drop the stream.
    return EventSourceResponse(event_stream(), ping=3)
