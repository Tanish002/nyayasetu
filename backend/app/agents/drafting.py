"""Drafting agent — generative document creation with its own slot-filling.

Two phases so we never pay for generation prematurely:
  preflight : cheap extraction of doc_type + fields, then compute missing required
              fields (returned as clarifying questions).
  generate  : only once all required fields are present, write the document.

This split lets the orchestrator collect clarifying questions from every agent in
one pass, ask the user once, and generate only when everything is ready.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_ai import Agent

from app.agents.models import fast_model, fast_settings, smart_model, smart_settings
from app.prompts.drafting import (
    DRAFT_DISCLAIMER,
    EXTRACTOR_SYSTEM,
    WRITER_SYSTEM,
    build_extractor_prompt,
    build_writer_prompt,
)
from app.schemas.drafting import (
    REQUIRED_FIELDS,
    DocType,
    DraftedDocument,
    DraftExtraction,
)
from app.utils.llm import run_agent_sync


@lru_cache
def _extractor() -> Agent[None, DraftExtraction]:
    return Agent(
        fast_model(), output_type=DraftExtraction, system_prompt=EXTRACTOR_SYSTEM,
        model_settings=fast_settings(),  # deterministic + thinking off = fast
        name="drafting_extractor",
    )


@lru_cache
def _writer() -> Agent[None, DraftedDocument]:
    return Agent(
        smart_model(), output_type=DraftedDocument, system_prompt=WRITER_SYSTEM,
        model_settings=smart_settings(),  # thinking off (Gemini) = faster drafts
        name="drafting_writer",
    )


def draft_preflight(
    question: str, known_facts: dict[str, str]
) -> tuple[DocType, dict[str, str], list[str]]:
    """Extract doc_type + fields; return (doc_type, fields, missing_questions)."""
    prompt = build_extractor_prompt(question, known_facts)
    ext = run_agent_sync(_extractor(), prompt).output

    # Merge remembered facts under extracted ones so previously-supplied fields
    # (carried in the conversation's context) also satisfy the required-field gate.
    fields = {**known_facts, **ext.fields}
    required = REQUIRED_FIELDS.get(ext.doc_type, [])
    questions = [q for key, q in required if not fields.get(key)]
    return ext.doc_type, fields, questions


def draft_generate(doc_type: DocType, fields: dict[str, str]) -> DraftedDocument:
    prompt = build_writer_prompt(doc_type, fields)
    doc = run_agent_sync(_writer(), prompt).output
    # Enforce our values over anything the model set for these.
    doc.doc_type = doc_type
    doc.disclaimer = DRAFT_DISCLAIMER
    return doc


if __name__ == "__main__":  # smoke test: uv run python -m app.agents.drafting
    q1 = "Draft an RTI to find out how much my city corporation spent on road repairs."
    dt, fields, missing = draft_preflight(q1, {})
    print(f"[{q1}]\n doc_type={dt.value}\n fields={fields}\n missing:")
    for m in missing:
        print("   -", m)

    print("\n--- now with fields supplied ---")
    full = {
        "applicant_name": "Asha Rao",
        "applicant_address": "12 MG Road, Bengaluru 560001",
        "public_authority": "Public Information Officer, BBMP",
        "information_sought": "Amount spent on road repairs in Ward 112 during 2024-25",
    }
    doc = draft_generate(DocType.RTI, full)
    print("TITLE:", doc.title)
    print(doc.body[:600], "...")
