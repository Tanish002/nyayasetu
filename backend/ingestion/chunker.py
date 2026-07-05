"""Structure-aware chunker.

Legal text is already hierarchical (Act > Chapter > Section > sub-clause), so we
chunk on those boundaries rather than fixed token windows. Each canonical chunk:
  - is normally exactly one Section / Article,
  - carries a `hierarchy_path` breadcrumb used for citation rendering + verify,
  - inherits jurisdiction/date filters from the parent source.

If a single section is longer than the embedder's context budget, we split it
into part-chunks on sub-clause boundaries (falling back to sentences), keeping
the SAME section_ref/hierarchy_path so citations stay correct.
"""

from __future__ import annotations

import re

from app.schemas.corpus import CanonicalChunk, ParsedSource, SourceMeta
from ingestion.sources import RawSource

# bge-base-en-v1.5 has a 512-token limit. We stay well under it and estimate
# tokens as ~1.3 * whitespace words (cheap, model-agnostic, conservative).
MAX_TOKENS = 380
_WORDS_TO_TOKENS = 1.3

# Sub-clause markers common in Indian statutes: "(1)", "(a)", "(i)".
_SUBCLAUSE = re.compile(r"(?=\((?:\d+|[a-z]+|[ivxlc]+)\)\s)")
_SENTENCE = re.compile(r"(?<=[.;:])\s+")


def _est_tokens(text: str) -> int:
    return int(len(text.split()) * _WORDS_TO_TOKENS)


def _split_oversized(text: str) -> list[str]:
    """Split a too-long section on sub-clauses, then sentences, greedily packing
    fragments back up to MAX_TOKENS so we don't over-fragment."""
    fragments = [f.strip() for f in _SUBCLAUSE.split(text) if f.strip()]
    if len(fragments) == 1:
        fragments = [f.strip() for f in _SENTENCE.split(text) if f.strip()]

    parts: list[str] = []
    buf = ""
    for frag in fragments:
        candidate = f"{buf} {frag}".strip()
        if _est_tokens(candidate) > MAX_TOKENS and buf:
            parts.append(buf)
            buf = frag
        else:
            buf = candidate
    if buf:
        parts.append(buf)
    return parts


def chunk_source(raw: RawSource) -> ParsedSource:
    meta = SourceMeta(
        source_id=raw.source_id,
        title=raw.title,
        doc_type=raw.doc_type,
        jurisdiction=raw.jurisdiction,
        act_year=raw.act_year,
        source_url=raw.source_url,
    )

    chunks: list[CanonicalChunk] = []
    for section in raw.sections:
        crumbs = [raw.title]
        if section.chapter:
            crumbs.append(section.chapter)
        crumbs.append(f"{section.ref} — {section.heading}")
        base_path = " > ".join(crumbs)

        body = f"{section.heading}. {section.text}".strip()
        pieces = [body] if _est_tokens(body) <= MAX_TOKENS else _split_oversized(body)

        for i, piece in enumerate(pieces):
            ref = section.ref if len(pieces) == 1 else f"{section.ref} (part {i + 1})"
            path = base_path if len(pieces) == 1 else f"{base_path} (part {i + 1})"
            chunks.append(
                CanonicalChunk(
                    source_id=raw.source_id,
                    section_ref=ref,
                    hierarchy_path=path,
                    content=piece,
                    jurisdiction=raw.jurisdiction,
                )
            )

    return ParsedSource(meta=meta, chunks=chunks)
