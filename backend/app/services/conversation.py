"""Conversation persistence + memory helpers.

Encapsulates all DB access for conversations/messages so routes stay thin. The
`context` dict on a conversation is the cross-turn memory (accumulated slots like
state); `history_text` renders recent turns for the orchestrator's prompts.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Conversation, Message

_HISTORY_TURNS = 8  # how many recent messages to feed back to the orchestrator


def create_conversation(
    session: Session, user_id: str, title: str = "New conversation"
) -> Conversation:
    convo = Conversation(user_id=user_id, title=title)
    session.add(convo)
    session.commit()
    session.refresh(convo)
    return convo


def get_conversation(
    session: Session, conversation_id: int, user_id: str | None = None
) -> Conversation | None:
    """Fetch a conversation, enforcing ownership when `user_id` is given so one
    visitor can't read another's chats (anonymous per-browser isolation)."""
    convo = session.get(Conversation, conversation_id)
    if convo is None:
        return None
    if user_id is not None and convo.user_id != user_id:
        return None
    return convo


def list_conversations(session: Session, user_id: str) -> list[Conversation]:
    stmt = (
        select(Conversation)
        .where(Conversation.user_id == user_id)
        .order_by(Conversation.updated_at.desc())
    )
    return list(session.scalars(stmt))


def add_message(
    session: Session,
    conversation_id: int,
    role: str,
    content: str,
    meta: dict | None = None,
    commit: bool = True,
) -> Message:
    # `commit=False` lets a turn batch several writes into one round trip to the
    # DB — important with a remote (Neon) database where each commit is a hop.
    msg = Message(conversation_id=conversation_id, role=role, content=content, meta=meta)
    session.add(msg)
    session.flush()
    if commit:
        session.commit()
    return msg


def update_context(
    session: Session, conversation: Conversation, updates: dict, commit: bool = True
) -> None:
    """Merge new slots into the conversation's memory (only non-empty values)."""
    merged = {**conversation.context, **{k: v for k, v in updates.items() if v}}
    if merged != conversation.context:
        conversation.context = merged
        if commit:
            session.commit()


def history_text(session: Session, conversation_id: int) -> str:
    """Recent transcript (excluding the just-added user turn is fine — it's passed
    separately as the question) rendered for prompt context."""
    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.id.desc())
        .limit(_HISTORY_TURNS)
    )
    recent = list(session.scalars(stmt))[::-1]
    return "\n".join(f"{m.role}: {m.content}" for m in recent)
