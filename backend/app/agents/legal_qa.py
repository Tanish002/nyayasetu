"""Legal QA agent — grounded question answering with a citation-verification gate.

Flow:
  1. Retrieve relevant sources via the Slice-1 hybrid pipeline.
  2. Ask Gemini (via PydanticAI) for a structured `LegalAnswer`, grounded ONLY in
     those sources.
  3. VERIFY every citation the model emitted against what we actually retrieved.
     Unverifiable citations are stripped (not shown), and recorded in
     `dropped_citations`. This is the anti-hallucination core: the model cannot
     make us display a section that isn't in the corpus.
  4. Assemble the 6-part `FinalAnswer` with our canonical disclaimer.

Note: clarifying-question / slot-filling behaviour (asking "which state?" before
answering) belongs to the ORCHESTRATOR in a later slice, not to this agent.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_ai import Agent
from sqlalchemy.orm import Session

from app.agents.models import smart_model, smart_settings
from app.prompts.legal_qa import DISCLAIMER, SYSTEM_PROMPT, build_user_prompt
from app.retrieval.retriever import retrieve
from app.schemas.agents import CitedSection, FinalAnswer, LawRef, LegalAnswer
from app.schemas.retrieval import Citation, RetrievedChunk
from app.utils.llm import run_agent_sync


@lru_cache
def _agent() -> Agent[None, LegalAnswer]:
    return Agent(
        smart_model(),
        output_type=LegalAnswer,
        system_prompt=SYSTEM_PROMPT,
        model_settings=smart_settings(),  # temp 0 (+ thinking off for Gemini)
        name="legal_qa",
    )


def _normalize_ref(ref: str) -> str:
    """Reduce a citation to its base section so it matches the corpus index:
    'S. 206 (part 1)' -> 'S. 206', 'S. 207 (1)' -> 'S. 207', 'S.207(1)' -> 'S.207'.
    Strips any trailing parenthetical (sub-section, clause, or chunk-part)."""
    return ref.split("(")[0].strip()


def _verify_citations(
    raw: LegalAnswer, chunks: list[RetrievedChunk]
) -> tuple[list[Citation], list[CitedSection]]:
    # Index the sources we actually retrieved, keyed by (slug, section).
    index: dict[tuple[str, str], Citation] = {}
    for c in chunks:
        index[(c.source_slug, c.base_ref)] = c.citation()

    verified: list[Citation] = []
    dropped: list[CitedSection] = []
    seen: set[tuple[str, str]] = set()

    for cited in raw.citations:
        key = (cited.source_slug.strip(), _normalize_ref(cited.section_ref))
        citation = index.get(key)
        if citation is None:
            dropped.append(cited)  # model cited something we never retrieved
        elif key not in seen:
            verified.append(citation)
            seen.add(key)
    return verified, dropped


def answer_legal_question(
    session: Session,
    question: str,
    jurisdictions: list[str] | None = None,
) -> FinalAnswer:
    juris = jurisdictions or ["central"]

    chunks = retrieve(session, question, top_k=6, jurisdictions=juris)
    prompt = build_user_prompt(question, chunks, juris)

    raw: LegalAnswer = run_agent_sync(_agent(), prompt).output

    verified, dropped = _verify_citations(raw, chunks)
    relevant_laws = [LawRef(statute=c.title, section=c.section_ref) for c in verified]

    return FinalAnswer(
        direct_answer=raw.direct_answer,
        explanation=raw.explanation,
        relevant_laws=relevant_laws,
        exceptions=raw.exceptions,
        citations=verified,
        disclaimer=DISCLAIMER,
        dropped_citations=dropped,
        grounded=bool(verified),
    )


if __name__ == "__main__":  # smoke test: uv run python -m app.agents.legal_qa
    from app.db.session import SessionLocal

    question = "I was stopped by a traffic police officer. Can they take my bike keys?"
    with SessionLocal() as session:
        ans = answer_legal_question(session, question)

    print(f"Q: {question}\n" + "=" * 70)
    print(f"\nDIRECT ANSWER\n{ans.direct_answer}")
    print(f"\nEXPLANATION\n{ans.explanation}")
    print("\nRELEVANT LAWS")
    for law in ans.relevant_laws:
        print(f"  • {law.statute} — {law.section}")
    print("\nEXCEPTIONS")
    for exc in ans.exceptions:
        print(f"  • {exc}")
    print("\nCITATIONS")
    for c in ans.citations:
        print(f"  • {c.section_ref} — {c.title}  <{c.source_url}>")
    print(f"\nGrounded: {ans.grounded} | Dropped (unverified): {ans.dropped_citations}")
    print(f"\nDISCLAIMER\n{ans.disclaimer}")
