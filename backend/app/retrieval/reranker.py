"""Cross-encoder reranker.

Bi-encoder retrieval (embeddings) is fast but coarse: it scores query and
document independently. A cross-encoder reads the query and each candidate
*together*, so it's far more precise about relevance — crucial for legal text
where two sections can look similar but only one actually answers the question.

Pattern: retrieve broad with hybrid search (cheap), then rerank the shortlist
(expensive but small). Dev uses a local MiniLM cross-encoder (no API key);
production can swap in Cohere/Voyage rerank behind this same interface.
"""

from __future__ import annotations

from app.schemas.retrieval import RetrievedChunk

RERANK_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"


class CrossEncoderReranker:
    def __init__(self, model_name: str = RERANK_MODEL) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        self._model = TextCrossEncoder(model_name=model_name)

    def rerank(
        self, query: str, chunks: list[RetrievedChunk], top_k: int
    ) -> list[RetrievedChunk]:
        scores = list(self._model.rerank(query, [c.content for c in chunks]))
        for chunk, score in zip(chunks, scores, strict=True):
            chunk.score = float(score)
        return sorted(chunks, key=lambda c: c.score, reverse=True)[:top_k]


class _IdentityReranker:
    """Fallback if the cross-encoder can't load — preserves fusion order so the
    pipeline still runs (degraded, never broken)."""

    def rerank(
        self, query: str, chunks: list[RetrievedChunk], top_k: int
    ) -> list[RetrievedChunk]:
        return chunks[:top_k]


_reranker: CrossEncoderReranker | _IdentityReranker | None = None


def get_reranker() -> CrossEncoderReranker | _IdentityReranker:
    global _reranker
    if _reranker is None:
        try:
            _reranker = CrossEncoderReranker()
        except Exception as exc:  # noqa: BLE001 — degrade gracefully
            print(f"[reranker] cross-encoder unavailable ({exc}); using identity.")
            _reranker = _IdentityReranker()
    return _reranker
