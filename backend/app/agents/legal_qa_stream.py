"""Streaming variant of the Legal QA agent.

Streams a grounded prose answer token-by-token (via `delta` chunks), then verifies
citations against what was actually retrieved and emits the citation cards. This
keeps the anti-hallucination property: only sections that were BOTH retrieved and
referenced in the answer are shown as citations; anything the model referenced but
we never retrieved is flagged.
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from functools import lru_cache

from pydantic_ai import Agent
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.agents.models import smart_model, smart_settings
from app.prompts.legal_qa import DISCLAIMER, STREAM_SYSTEM, build_user_prompt
from app.retrieval.retriever import retrieve
from app.schemas.retrieval import RetrievedChunk

_SEC_IN_TEXT = re.compile(r"(?:section|sec\.?|s\.?)\s*(\d+)", re.IGNORECASE)
_ART_IN_TEXT = re.compile(r"article\s*(\d+)", re.IGNORECASE)


@lru_cache
def _stream_agent() -> Agent[None, str]:
    return Agent(
        smart_model(), output_type=str, system_prompt=STREAM_SYSTEM,
        model_settings=smart_settings(), name="legal_qa_stream",
    )


def _key_from_ref(ref: str) -> tuple[str, str] | None:
    """'S. 207' -> ('S','207'), 'Article 21' -> ('A','21'), 'S. 2(7)' -> ('S','2')."""
    if m := re.match(r"Article\s*(\d+)", ref, re.IGNORECASE):
        return ("A", m.group(1))
    if m := re.match(r"S\.?\s*(\d+)", ref, re.IGNORECASE):
        return ("S", m.group(1))
    return None


def _keys_in_text(text: str) -> set[tuple[str, str]]:
    keys = {("S", m.group(1)) for m in _SEC_IN_TEXT.finditer(text)}
    keys |= {("A", m.group(1)) for m in _ART_IN_TEXT.finditer(text)}
    return keys


def _verify(text: str, chunks: list[RetrievedChunk]) -> dict:
    # Index retrieved sources by (type, number).
    index: dict[tuple[str, str], object] = {}
    for c in chunks:
        key = _key_from_ref(c.base_ref)
        if key and key not in index:
            index[key] = c.citation()

    mentioned = _keys_in_text(text)
    verified = [index[k].model_dump() for k in index if k in mentioned]  # type: ignore[attr-defined]
    # Referenced in the answer but never retrieved -> possible fabrication, flagged.
    dropped = [f"{t} {n}" for (t, n) in mentioned if (t, n) not in index]
    return {
        "citations": verified,
        "grounded": bool(verified),
        "dropped_citations": dropped,
        "disclaimer": DISCLAIMER,
    }


async def stream_answer(
    session: Session, question: str, jurisdictions: list[str]
) -> AsyncIterator[tuple[str, object]]:
    """Yields ("delta", text_chunk) as the answer streams, then ("meta", {...})
    with verified citations, grounded flag, and the disclaimer."""
    chunks = await run_in_threadpool(
        retrieve, session, question, top_k=6, jurisdictions=jurisdictions
    )
    prompt = build_user_prompt(question, chunks, jurisdictions)

    parts: list[str] = []
    async with _stream_agent().run_stream(prompt) as result:
        async for delta in result.stream_text(delta=True):
            parts.append(delta)
            yield ("delta", delta)

    yield ("meta", _verify("".join(parts), chunks))
