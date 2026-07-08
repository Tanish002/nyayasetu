"""Conversation CRUD — scoped to an anonymous per-browser client id."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.schemas.api import ConversationDetail, ConversationOut
from app.services import conversation as convo_svc

router = APIRouter(prefix="/api/conversations", tags=["conversations"])

# Each browser sends a random id (see the frontend). Conversations are scoped to
# it so visitors only ever see their own chats — no login required.
ClientId = Annotated[str, Header(alias="X-Client-Id")]


@router.get("", response_model=list[ConversationOut])
def list_conversations(client_id: ClientId = "anon", session: Session = Depends(get_session)):
    return convo_svc.list_conversations(session, client_id)


@router.post("", response_model=ConversationOut, status_code=201)
def create_conversation(client_id: ClientId = "anon", session: Session = Depends(get_session)):
    return convo_svc.create_conversation(session, user_id=client_id)


@router.get("/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation_id: int,
    client_id: ClientId = "anon",
    session: Session = Depends(get_session),
):
    convo = convo_svc.get_conversation(session, conversation_id, user_id=client_id)
    if convo is None:
        raise HTTPException(status_code=404, detail="conversation not found")
    return convo
