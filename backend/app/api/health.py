"""Health check — liveness + DB reachability + corpus size."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import func, select

from app.db.models import Chunk
from app.db.session import SessionLocal

router = APIRouter(tags=["health"])


@router.get("/health")
def health():
    try:
        with SessionLocal() as session:
            chunks = session.scalar(select(func.count()).select_from(Chunk))
        return {"status": "ok", "database": "ok", "corpus_chunks": chunks}
    except Exception as exc:  # noqa: BLE001
        return {"status": "degraded", "database": "error", "detail": str(exc)}
