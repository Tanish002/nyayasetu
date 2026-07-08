"""Chat turn processing — async, truly streaming.

Emits SSE events live as work happens: status updates, then either clarifying
questions, a small-talk message, or a streamed answer (`delta` chunks) followed by
verified citations, and/or a drafted document. Persists the turn at the end.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from starlette.concurrency import run_in_threadpool

from app.agents.drafting import draft_generate
from app.agents.legal_qa_stream import stream_answer
from app.agents.orchestrator import classify_async, decide
from app.db.session import SessionLocal
from app.services import conversation as convo_svc


def _no_control(context: dict) -> dict:
    # Control flags (prefixed "_") are memory bookkeeping, not facts for the agents.
    return {k: v for k, v in context.items() if not k.startswith("_")}


async def stream_turn(
    conversation_id: int, client_id: str, message: str
) -> AsyncIterator[tuple[str, dict]]:
    """Async generator of (event_type, payload) for one chat turn."""
    session = SessionLocal()
    try:
        convo = convo_svc.get_conversation(session, conversation_id, user_id=client_id)
        if convo is None:
            yield ("error", {"detail": "conversation not found"})
            return

        convo_svc.add_message(session, conversation_id, "user", message, commit=False)
        known_facts = _no_control(convo.context)
        history = convo_svc.history_text(session, conversation_id)
        ask_situational = "_clarified" not in convo.context

        yield ("status", {"stage": "analyzing"})
        plan = await classify_async(message, known_facts, history)
        convo_svc.update_context(session, convo, {"state": plan.jurisdiction_state}, commit=False)

        known_facts = _no_control(convo.context)
        decision = await run_in_threadpool(
            decide, session, message, plan, known_facts, history, ask_situational
        )
        intents = [i.value for i in decision.intents]

        # --- Small talk / not-yet-built ---
        if decision.kind == "message":
            convo_svc.add_message(
                session, conversation_id, "assistant", decision.message,
                meta={"kind": "message", "intents": intents, "text": decision.message},
                commit=False,
            )
            session.commit()
            yield ("message", {"intents": intents, "text": decision.message})
            yield ("done", {"conversation_id": conversation_id})
            return

        # --- Clarifying questions ---
        if decision.kind == "clarify":
            convo_svc.update_context(session, convo, {"_clarified": True}, commit=False)
            meta = {
                "kind": "clarify", "intents": intents,
                "questions": decision.questions, "rationale": decision.rationale,
            }
            convo_svc.add_message(
                session, conversation_id, "assistant", "\n".join(decision.questions),
                meta=meta, commit=False,
            )
            session.commit()
            yield ("clarify", {"intents": intents, **{k: meta[k] for k in ("questions", "rationale")}})
            yield ("done", {"conversation_id": conversation_id})
            return

        # --- Execute: stream the grounded answer, then draft (if any) ---
        answer_text = ""
        answer_meta: dict = {}
        if decision.do_qa:
            yield ("status", {"stage": "searching legal sources"})
            async for kind, payload in stream_answer(session, decision.enriched, decision.jurisdictions):
                if kind == "delta":
                    answer_text += payload  # type: ignore[operator]
                    yield ("delta", {"text": payload})
                else:  # meta
                    answer_meta = payload  # type: ignore[assignment]
                    yield ("answer_meta", {"intents": intents, **answer_meta})

        document = None
        if decision.do_draft and decision.draft_doc_type is not None:
            yield ("status", {"stage": "drafting your document"})
            document = await run_in_threadpool(
                draft_generate, decision.draft_doc_type, decision.draft_fields
            )
            yield ("document", document.model_dump())

        # Persist the whole assistant turn.
        meta = {
            "kind": "answer", "intents": intents, "text": answer_text,
            "citations": answer_meta.get("citations", []),
            "grounded": answer_meta.get("grounded"),
            "dropped_citations": answer_meta.get("dropped_citations", []),
            "disclaimer": answer_meta.get("disclaimer", ""),
            "document": document.model_dump() if document else None,
        }
        content = answer_text or (document.title if document else "")
        convo_svc.add_message(session, conversation_id, "assistant", content, meta=meta, commit=False)
        session.commit()
        yield ("done", {"conversation_id": conversation_id})
    finally:
        session.close()
