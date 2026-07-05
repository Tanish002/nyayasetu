"""Conversation CRUD — list, fetch (with messages), create."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.schemas.api import ConversationDetail, ConversationOut
from app.services import conversation as convo_svc

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


@router.get("", response_model=list[ConversationOut])
def list_conversations(session: Session = Depends(get_session)):
    return convo_svc.list_conversations(session)


@router.post("", response_model=ConversationOut, status_code=201)
def create_conversation(session: Session = Depends(get_session)):
    return convo_svc.create_conversation(session)


@router.get("/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: int, session: Session = Depends(get_session)):
    convo = convo_svc.get_conversation(session, conversation_id)
    if convo is None:
        raise HTTPException(status_code=404, detail="conversation not found")
    return convo
