"""Embedder abstraction.

Retrieval quality depends on using the SAME model for documents and queries, and
on respecting each model's query/document asymmetry:

  - BGE models expect a special instruction prefix on QUERIES but not on
    documents. fastembed handles this via `.query_embed()` vs `.embed()`.

We hide all of that behind a small `Embedder` protocol so the loader and the
retriever just call `embed_documents` / `embed_query`. Swapping to voyage-law-2
in production is a config change, not a code change.
"""

from __future__ import annotations

from typing import Protocol

from app.config import settings


class Embedder(Protocol):
    dim: int

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class FastEmbedEmbedder:
    """Local, no-API-key embedder for development."""

    def __init__(self, model_name: str, dim: int) -> None:
        from fastembed import TextEmbedding  # lazy: heavy import / model download

        self.dim = dim
        self._model = TextEmbedding(model_name=model_name)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [v.tolist() for v in self._model.embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        # query_embed applies the model's retrieval instruction prefix.
        return next(self._model.query_embed(text)).tolist()


_embedder: Embedder | None = None


def get_embedder() -> Embedder:
    """Process-wide singleton (model load / download happens once)."""
    global _embedder
    if _embedder is None:
        if settings.embedding_provider == "fastembed":
            _embedder = FastEmbedEmbedder(settings.embedding_model, settings.embedding_dim)
        else:
            raise NotImplementedError(
                "voyage provider is a prod upgrade — add VoyageEmbedder here."
            )
    return _embedder
