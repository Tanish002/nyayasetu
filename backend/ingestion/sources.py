"""Raw source schema — the on-disk JSON format authors write before ingestion.

This is intentionally simpler than the canonical schema: a human (or a scraper)
provides a document's metadata and its sections as authored. The chunker turns
this into `ParsedSource` (canonical chunks with hierarchy paths, filters, etc.).

Keeping the *raw* format separate from the *canonical* format means we can
change how we chunk/normalize without rewriting source files.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel

from app.schemas.corpus import DocType


class RawSection(BaseModel):
    ref: str                 # citation ref, e.g. "S. 207" or "Article 21"
    heading: str
    chapter: str | None = None   # e.g. "Ch. XIII — Offences, Penalties and Procedure"
    text: str


class RawSource(BaseModel):
    source_id: str
    title: str
    doc_type: DocType
    jurisdiction: str = "central"
    act_year: int | None = None
    source_url: str | None = None
    sections: list[RawSection]


def load_raw_source(path: str | Path) -> RawSource:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return RawSource.model_validate(data)
