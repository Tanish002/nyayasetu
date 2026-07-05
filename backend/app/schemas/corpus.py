"""Canonical corpus schema.

Every legal source — a Bare Act, a Constitutional article, a judgment — is
normalized into these shapes *before* it ever touches the database or the
embedder. Keeping one canonical representation is what lets retrieval filter
reliably by jurisdiction/date and lets us verify citations against structure.

The hierarchy matters in law: a Section's meaning depends on its Act and
Chapter. We preserve that path instead of flattening text into blobs.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field


class DocType(StrEnum):
    ACT = "act"                    # Bare Act / statute
    CONSTITUTION = "constitution"  # Constitution of India (articles)
    JUDGMENT = "judgment"          # SC / HC judgment
    RULE = "rule"                  # subordinate rules / notifications


class Jurisdiction(StrEnum):
    """India has Central law plus State law. Many acts are Central but their
    rules/fines vary by State, so jurisdiction is first-class metadata used
    both for retrieval filtering and for slot-filling in the orchestrator.
    """

    CENTRAL = "central"
    # States use the "state:<code>" convention, e.g. state:KA (Karnataka).
    # Kept as free string on the model; validated at ingestion time.


class SourceMeta(BaseModel):
    """Document-level metadata (one per Act / Constitution / judgment)."""

    source_id: str = Field(description="Stable slug, e.g. 'mv-act-1988'")
    title: str
    doc_type: DocType
    jurisdiction: str = Field(
        default="central",
        description="'central' or 'state:<code>' (e.g. 'state:KA')",
    )
    act_year: int | None = None
    source_url: str | None = None
    effective_date: date | None = None
    repealed: bool = False


class CanonicalChunk(BaseModel):
    """A single retrievable unit — normally one Section / Article / paragraph.

    Chunking is structure-aware (see ingestion.chunker): we split on legal
    boundaries, not fixed token windows, and carry the full hierarchy path so
    citations can be rendered and verified precisely.
    """

    source_id: str
    # Human/citation reference, e.g. "S. 207" or "Article 21".
    section_ref: str
    # Full breadcrumb, e.g. "Motor Vehicles Act, 1988 > Ch. XIII > S. 207".
    hierarchy_path: str
    content: str
    # Denormalized from SourceMeta for fast filtering at query time.
    jurisdiction: str = "central"
    effective_date: date | None = None
    repealed: bool = False


class ParsedSource(BaseModel):
    """What the ingestion parser emits for one document: its metadata plus the
    ordered list of canonical chunks extracted from it.
    """

    meta: SourceMeta
    chunks: list[CanonicalChunk]
