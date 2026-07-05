"""Load a ParsedSource into Postgres: embeddings + full-text vector.

Idempotent: re-ingesting a source replaces its rows (delete-then-insert keyed on
source_id), so you can iterate on the corpus freely without duplicates.
"""

from __future__ import annotations

from sqlalchemy import delete, text
from sqlalchemy.orm import Session

from app.db.models import Chunk, LegalSource
from app.retrieval.embedder import get_embedder
from app.schemas.corpus import ParsedSource


def load_source(session: Session, parsed: ParsedSource) -> int:
    meta = parsed.meta

    # Upsert the source row.
    source = session.query(LegalSource).filter_by(source_id=meta.source_id).one_or_none()
    if source is None:
        source = LegalSource(source_id=meta.source_id)
        session.add(source)
    source.title = meta.title
    source.doc_type = meta.doc_type
    source.jurisdiction = meta.jurisdiction
    source.act_year = meta.act_year
    source.source_url = meta.source_url
    source.effective_date = meta.effective_date
    source.repealed = meta.repealed
    session.flush()  # assign source.id

    # Replace existing chunks for idempotent re-ingest.
    session.execute(delete(Chunk).where(Chunk.source_id == source.id))

    embedder = get_embedder()
    vectors = embedder.embed_documents([c.content for c in parsed.chunks])

    for canonical, vector in zip(parsed.chunks, vectors, strict=True):
        session.add(
            Chunk(
                source_id=source.id,
                section_ref=canonical.section_ref,
                hierarchy_path=canonical.hierarchy_path,
                content=canonical.content,
                jurisdiction=canonical.jurisdiction,
                effective_date=canonical.effective_date,
                repealed=canonical.repealed,
                embedding=vector,
            )
        )
    session.flush()

    # Populate the full-text search vector for the keyword side of hybrid search.
    session.execute(
        text(
            "UPDATE chunks SET tsv = to_tsvector('english', content) "
            "WHERE source_id = :sid"
        ),
        {"sid": source.id},
    )
    session.commit()
    return len(parsed.chunks)
