"""Chat turn processing — the glue between the orchestrator and persistence.

`process_turn` is a generator of SSE-ready events so the API can stream progress
("analyzing", "searching legal sources") and then the final result. It also
persists the user + assistant messages and updates the conversation's memory
(extracted state) so clarifying answers carry over to later turns.
"""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy.orm import Session

from app.agents.orchestrator import classify, route
from app.schemas.orchestrator import (
    AssistantTurn,
    ClarifyingQuestions,
    Intent,
    MessageResponse,
    QA_INTENTS,
)
from app.services import conversation as convo_svc


def _result_event(result) -> dict:
    """Serialize an OrchestratorResult into an SSE event payload."""
    if isinstance(result, ClarifyingQuestions):
        return {
            "event": "clarify",
            "data": {
                "intents": [i.value for i in result.intents],
                "questions": result.questions,
                "rationale": result.rationale,
            },
        }
    if isinstance(result, MessageResponse):
        return {
            "event": "message",
            "data": {"intents": [i.value for i in result.intents], "text": result.text},
        }
    if isinstance(result, AssistantTurn):
        return {
            "event": "turn",
            "data": {
                "intents": [i.value for i in result.intents],
                "summary": result.summary,
                "answer": result.answer.model_dump() if result.answer else None,
                "document": result.document.model_dump() if result.document else None,
            },
        }
    raise TypeError(f"unknown result type {type(result)!r}")


def _assistant_content(result) -> str:
    """Plain-text form persisted as the assistant message body."""
    if isinstance(result, ClarifyingQuestions):
        return "\n".join(result.questions)
    if isinstance(result, MessageResponse):
        return result.text
    # AssistantTurn: prefer the answer, else the document title, else the summary.
    if result.answer:
        return result.answer.direct_answer
    if result.document:
        return result.document.title
    return result.summary or ""


def process_turn(
    session: Session, conversation_id: int, message: str
) -> Iterator[dict]:
    convo = convo_svc.get_conversation(session, conversation_id)
    if convo is None:
        yield {"event": "error", "data": {"detail": "conversation not found"}}
        return

    # All DB writes below use commit=False and are flushed to a single commit at
    # the end — one round trip to Neon per turn instead of three or four.
    convo_svc.add_message(session, conversation_id, "user", message, commit=False)
    # Control flags (prefixed "_") are memory bookkeeping, not facts for the agents.
    known_facts = {k: v for k, v in convo.context.items() if not k.startswith("_")}
    history = convo_svc.history_text(session, conversation_id)
    ask_situational = "_clarified" not in convo.context

    yield {"event": "status", "data": {"stage": "analyzing"}}
    plan = classify(message, known_facts, history)

    # Record newly extracted state (cross-turn memory).
    convo_svc.update_context(session, convo, {"state": plan.jurisdiction_state}, commit=False)

    if not plan.clarifying_questions:
        if set(plan.intents) & QA_INTENTS:
            yield {"event": "status", "data": {"stage": "searching legal sources"}}
        if Intent.DRAFTING in plan.intents:
            yield {"event": "status", "data": {"stage": "drafting your document"}}

    known_facts = {k: v for k, v in convo.context.items() if not k.startswith("_")}
    result = route(session, message, plan, known_facts, history, ask_situational=ask_situational)

    # Once we've asked the one-time situational questions, don't ask them again.
    if isinstance(result, ClarifyingQuestions):
        convo_svc.update_context(session, convo, {"_clarified": True}, commit=False)

    event = _result_event(result)
    convo_svc.add_message(
        session, conversation_id, "assistant", _assistant_content(result),
        meta=event["data"], commit=False,
    )
    session.commit()  # single round trip persists the whole turn
    yield event
    yield {"event": "done", "data": {"conversation_id": conversation_id}}
