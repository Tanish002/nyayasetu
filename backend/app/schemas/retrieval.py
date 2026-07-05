"""Retrieval result shapes.

A `RetrievedChunk` is what search returns; a `Citation` is the trimmed, user-facing
provenance we attach to answers. Keeping them separate means the agent layer
cites sources without leaking internal scores/ids into the response.
"""

from __future__ import annotations

from pydantic import BaseModel


class RetrievedChunk(BaseModel):
    chunk_id: int
    source_slug: str          # e.g. "mv-act-1988"
    title: str                # e.g. "Motor Vehicles Act, 1988"
    section_ref: str          # e.g. "S. 207"
    hierarchy_path: str
    content: str
    source_url: str | None
    jurisdiction: str
    score: float              # fusion or rerank score (higher = better)

    def citation(self) -> "Citation":
        return Citation(
            source_slug=self.source_slug,
            title=self.title,
            section_ref=self.base_ref,
            hierarchy_path=self.hierarchy_path,
            source_url=self.source_url,
        )

    @property
    def base_ref(self) -> str:
        """'S. 206 (part 1)' -> 'S. 206' so split chunks cite the whole section."""
        return self.section_ref.split(" (part")[0]


class Citation(BaseModel):
    source_slug: str
    title: str
    section_ref: str
    hierarchy_path: str
    source_url: str | None
