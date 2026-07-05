"""Hybrid retrieval over the legal corpus.

Legal queries mix *meaning* ("can they take my keys") with *exact tokens*
("Section 207", "driving licence"). Pure vector search misses the tokens; pure
keyword search misses the paraphrase. So we run BOTH and fuse them:

  dense    : pgvector cosine ANN over embeddings
  keyword  : Postgres full-text (tsv @@ websearch_to_tsquery)
  fuse     : Reciprocal Rank Fusion (RRF) — rank-based, no score calibration needed

Metadata filters (jurisdiction, repealed) are applied in SQL so out-of-scope or
repealed law never reaches the model. The fused candidates are then reranked by a
cross-encoder (see reranker.py) for final precision.
"""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.retrieval.embedder import get_embedder
from app.retrieval.reranker import get_reranker
from app.schemas.retrieval import RetrievedChunk

RRF_K = 60  # standard RRF damping constant


def _vec_literal(vec: list[float]) -> str:
    return "[" + ",".join(f"{x:.8f}" for x in vec) + "]"


def _dense_ids(session: Session, qvec: list[float], juris: list[str], k: int) -> list[int]:
    rows = session.execute(
        text(
            "SELECT id FROM chunks "
            "WHERE jurisdiction = ANY(:juris) AND repealed = false "
            "ORDER BY embedding <=> CAST(:q AS vector) LIMIT :k"
        ),
        {"q": _vec_literal(qvec), "juris": juris, "k": k},
    ).all()
    return [r[0] for r in rows]


def _keyword_ids(session: Session, query: str, juris: list[str], k: int) -> list[int]:
    rows = session.execute(
        text(
            "SELECT id FROM chunks "
            "WHERE jurisdiction = ANY(:juris) AND repealed = false "
            "AND tsv @@ websearch_to_tsquery('english', :q) "
            "ORDER BY ts_rank(tsv, websearch_to_tsquery('english', :q)) DESC LIMIT :k"
        ),
        {"q": query, "juris": juris, "k": k},
    ).all()
    return [r[0] for r in rows]


def _rrf(dense: list[int], keyword: list[int]) -> list[int]:
    scores: dict[int, float] = defaultdict(float)
    for rank, cid in enumerate(dense):
        scores[cid] += 1.0 / (RRF_K + rank + 1)
    for rank, cid in enumerate(keyword):
        scores[cid] += 1.0 / (RRF_K + rank + 1)
    return sorted(scores, key=lambda c: scores[c], reverse=True)


def _hydrate(session: Session, ids: list[int]) -> dict[int, RetrievedChunk]:
    if not ids:
        return {}
    rows = session.execute(
        text(
            "SELECT c.id, ls.source_id, ls.title, c.section_ref, c.hierarchy_path, "
            "c.content, ls.source_url, c.jurisdiction "
            "FROM chunks c JOIN legal_sources ls ON ls.id = c.source_id "
            "WHERE c.id = ANY(:ids)"
        ),
        {"ids": ids},
    ).all()
    return {
        r[0]: RetrievedChunk(
            chunk_id=r[0], source_slug=r[1], title=r[2], section_ref=r[3],
            hierarchy_path=r[4], content=r[5], source_url=r[6], jurisdiction=r[7],
            score=0.0,
        )
        for r in rows
    }


def retrieve(
    session: Session,
    query: str,
    *,
    top_k: int = 5,
    candidate_k: int = 20,
    jurisdictions: list[str] | None = None,
    use_rerank: bool = True,
) -> list[RetrievedChunk]:
    """Hybrid search -> RRF fusion -> (optional) cross-encoder rerank -> top_k."""
    juris = jurisdictions or ["central"]

    qvec = get_embedder().embed_query(query)
    fused = _rrf(
        _dense_ids(session, qvec, juris, candidate_k),
        _keyword_ids(session, query, juris, candidate_k),
    )
    by_id = _hydrate(session, fused)
    candidates = [by_id[cid] for cid in fused if cid in by_id]

    if use_rerank and candidates:
        return get_reranker().rerank(query, candidates, top_k)

    # Fusion-only: attach RRF rank as a descending score for transparency.
    for i, chunk in enumerate(candidates):
        chunk.score = 1.0 / (i + 1)
    return candidates[:top_k]


if __name__ == "__main__":  # quick manual probe: uv run python -m app.retrieval.retriever "..."
    import sys

    from app.db.session import SessionLocal

    q = " ".join(sys.argv[1:]) or "can traffic police take my bike keys"
    with SessionLocal() as s:
        print(f"query: {q!r}\n")
        for i, c in enumerate(retrieve(s, q, top_k=5), 1):
            print(f"{i}. [{c.score:.3f}] {c.base_ref} — {c.title}")
            print(f"   {c.content[:110]}...\n")
