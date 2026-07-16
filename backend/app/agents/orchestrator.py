"""Orchestrator — routes a turn to clarifying questions, an answer, or a message.

Workflow (Slice 3, Step 1):
  1. Classify intent + extract state + gather missing slots (cheap model).
  2. SLOT-FILLING GATE: if the answer is state-dependent and we don't know the
     state, or the classifier flagged missing facts, return clarifying questions
     and stop — no agent runs yet. (This is the "ask which state? was it seized?"
     behaviour from the spec, made deterministic rather than hoped-for.)
  3. Otherwise DELEGATE to the grounded Legal QA agent, folding known facts into
     the question and passing jurisdiction filters.

Drafting and small talk are handled with plain messages for now; the Drafting
agent and multi-agent fan-out arrive in later steps.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache

from pydantic_ai import Agent
from sqlalchemy.orm import Session

from pydantic_ai import Agent

from app.agents.drafting import draft_generate, draft_preflight
from app.agents.legal_qa import answer_legal_question
from app.agents.models import fast_model, fast_settings
from app.agents.smalltalk import smalltalk_reply
from app.prompts.orchestrator import CLASSIFIER_SYSTEM, build_classifier_prompt
from app.schemas.agents import FinalAnswer
from app.schemas.drafting import DraftedDocument
from app.schemas.orchestrator import (
    QA_INTENTS,
    AssistantTurn,
    ClarifyingQuestions,
    Intent,
    MessageResponse,
    OrchestratorPlan,
    OrchestratorResult,
)
from app.utils.llm import run_agent_sync

# Minimal State/UT -> code map for jurisdiction filtering. Extend as the corpus
# gains state-specific law; unknown states simply fall back to central-only.
_STATE_CODES = {
    "karnataka": "KA", "maharashtra": "MH", "delhi": "DL", "tamil nadu": "TN",
    "uttar pradesh": "UP", "west bengal": "WB", "kerala": "KL", "gujarat": "GJ",
    "rajasthan": "RJ", "telangana": "TG", "andhra pradesh": "AP",
}

# Fallback used only if the smalltalk model call fails (rate limit / upstream error),
# so a non-legal turn never breaks — it just degrades to this canned line.
_SMALLTALK_MSG = (
    "Hello! I'm an AI legal assistant for Indian law. I can explain your legal "
    "rights, research laws and sections, outline procedures (like filing an FIR or "
    "RTI), and check eligibility — all with citations. What would you like to know?"
)


@lru_cache
def _classifier() -> Agent[None, OrchestratorPlan]:
    return Agent(
        fast_model(),
        output_type=OrchestratorPlan,
        system_prompt=CLASSIFIER_SYSTEM,
        # temp 0 (deterministic routing) + thinking off for Gemini (faster).
        model_settings=fast_settings(),
        name="orchestrator_classifier",
    )


def _synthesize(answer: FinalAnswer | None, document: DraftedDocument | None) -> str:
    """Deterministic framing for multi-agent turns — no LLM call, so a fan-out
    turn makes one fewer request (helps stay under the free-tier rate limit)."""
    have = []
    if answer:
        have.append("an explanation of the relevant law")
    if document:
        have.append(f"a draft {document.doc_type.value.replace('_', ' ')}")
    return "Here's " + " and ".join(have) + " — please review and edit as needed."


def _jurisdictions(state: str | None) -> list[str]:
    juris = ["central"]
    if state and (code := _STATE_CODES.get(state.strip().lower())):
        juris.append(f"state:{code}")
    return juris


def _enrich_question(question: str, known_facts: dict[str, str], history: str = "") -> str:
    parts = [question]
    if known_facts:
        parts.append("(Known facts: " + "; ".join(f"{k}: {v}" for k, v in known_facts.items()) + ")")
    if history:
        parts.append(f"(Conversation so far:\n{history})")
    return "\n\n".join(parts)


def classify(
    question: str, known_facts: dict[str, str], history: str = ""
) -> OrchestratorPlan:
    prompt = build_classifier_prompt(question, known_facts, history)
    return run_agent_sync(_classifier(), prompt).output


async def classify_async(
    question: str, known_facts: dict[str, str], history: str = ""
) -> OrchestratorPlan:
    prompt = build_classifier_prompt(question, known_facts, history)
    result = await _classifier().run(prompt)
    return result.output


@dataclass
class TurnDecision:
    """Outcome of the routing gate, WITHOUT executing the QA/drafting agents — so a
    streaming caller can run them itself and stream the results."""

    kind: str  # "clarify" | "message" | "execute"
    intents: list[Intent]
    questions: list[str] = field(default_factory=list)
    rationale: str = ""
    message: str = ""
    do_qa: bool = False
    do_draft: bool = False
    draft_doc_type: object | None = None
    draft_fields: dict[str, str] = field(default_factory=dict)
    jurisdictions: list[str] = field(default_factory=lambda: ["central"])
    enriched: str = ""


def decide(
    session: Session,
    question: str,
    plan: OrchestratorPlan,
    known_facts: dict[str, str],
    history: str = "",
    ask_situational: bool = True,
) -> TurnDecision:
    """Gate logic shared by the sync `route` and the streaming chat service."""
    intents = set(plan.intents)
    do_qa = bool(intents & QA_INTENTS)
    do_draft = Intent.DRAFTING in intents

    if not do_qa and not do_draft:
        try:
            message = smalltalk_reply(question, history) or _SMALLTALK_MSG
        except Exception:  # noqa: BLE001 — never fail a turn on the smalltalk reply
            message = _SMALLTALK_MSG
        return TurnDecision(kind="message", intents=plan.intents, message=message)

    state = plan.jurisdiction_state or known_facts.get("state")
    facts = dict(known_facts)
    if state:
        facts.setdefault("state", state)
    enriched = _enrich_question(question, facts, history)

    questions: list[str] = []
    draft_doc_type = None
    draft_fields: dict[str, str] = {}

    if do_draft:
        draft_doc_type, draft_fields, draft_questions = draft_preflight(enriched, facts)
        questions.extend(draft_questions)
    else:
        if ask_situational:
            questions.extend(plan.clarifying_questions)
        if do_qa and plan.jurisdiction_sensitive and not state and not any(
            "state" in q.lower() for q in questions
        ):
            questions.insert(0, "Which State or Union Territory are you in?")

    if questions:
        return TurnDecision(
            kind="clarify", intents=plan.intents,
            questions=_dedupe(questions), rationale=plan.rationale,
        )

    return TurnDecision(
        kind="execute", intents=plan.intents, do_qa=do_qa, do_draft=do_draft,
        draft_doc_type=draft_doc_type, draft_fields=draft_fields,
        jurisdictions=_jurisdictions(state), enriched=enriched,
    )


def _dedupe(questions: list[str]) -> list[str]:
    seen, out = set(), []
    for q in questions:
        key = q.strip().lower()
        if key not in seen:
            seen.add(key)
            out.append(q)
    return out


def route(
    session: Session,
    question: str,
    plan: OrchestratorPlan,
    known_facts: dict[str, str],
    history: str = "",
    ask_situational: bool = True,
) -> OrchestratorResult:
    """Fan out a classified plan across agents: gather clarifications from ALL of
    them first (ask once), then run each, then synthesize.

    `ask_situational` gates the classifier's open-ended follow-ups to the first
    turn so the clarifying loop always terminates. The deterministic gates
    (jurisdiction state, drafting required-fields) always apply and self-terminate
    once satisfied.

    Pure of LLM classification (that already happened in `classify`), so callers
    can persist extracted state before delegating without a second classify call.
    """
    d = decide(session, question, plan, known_facts, history, ask_situational)

    if d.kind == "message":
        return MessageResponse(intents=d.intents, text=d.message)
    if d.kind == "clarify":
        return ClarifyingQuestions(
            intents=d.intents, questions=d.questions, rationale=d.rationale
        )

    answer = answer_legal_question(session, d.enriched, jurisdictions=d.jurisdictions) if d.do_qa else None
    document = (
        draft_generate(d.draft_doc_type, d.draft_fields)  # type: ignore[arg-type]
        if d.do_draft and d.draft_doc_type is not None
        else None
    )
    summary = _synthesize(answer, document) if (answer and document) else None
    return AssistantTurn(intents=d.intents, summary=summary, answer=answer, document=document)


def handle_turn(
    session: Session,
    question: str,
    known_facts: dict[str, str] | None = None,
    history: str = "",
) -> OrchestratorResult:
    """Convenience: classify + route in one call (used by tests / scripts)."""
    facts = dict(known_facts or {})
    plan = classify(question, facts, history)
    return route(session, question, plan, facts, history)


if __name__ == "__main__":  # smoke test: uv run python -m app.agents.orchestrator
    from app.db.session import SessionLocal

    q = "I was stopped by a traffic police officer. Can they take my bike keys?"

    def show(result: OrchestratorResult) -> None:
        print(f"\n[{result.kind}] intents={[i.value for i in result.intents]}")
        if isinstance(result, ClarifyingQuestions):
            print("rationale:", result.rationale)
            for i, question in enumerate(result.questions, 1):
                print(f"  Q{i}. {question}")
        elif isinstance(result, MessageResponse):
            print(result.text)
        else:  # AssistantTurn
            if result.summary:
                print("SUMMARY:", result.summary)
            if result.answer:
                a = result.answer
                print("DIRECT:", a.direct_answer)
                print("CITES:", [c.section_ref for c in a.citations], "| grounded:", a.grounded)
            if result.document:
                print(f"DOCUMENT [{result.document.doc_type.value}]:", result.document.title)

    with SessionLocal() as session:
        print("=" * 70, "\nTURN 1 — no context (expect clarifying questions)")
        show(handle_turn(session, q))

        print("\n" + "=" * 70, "\nTURN 2 — user answered (expect grounded answer)")
        facts = {
            "state": "Karnataka",
            "accident": "no",
            "vehicle_seized": "yes — no valid registration certificate",
            "intoxicated": "no",
        }
        show(handle_turn(session, q, known_facts=facts))
