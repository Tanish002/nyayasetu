"""FastAPI application entrypoint.

Wires the routers, CORS (for the future Next.js frontend), and ensures tables
exist on startup. Run locally with:  uv run uvicorn app.main:app --reload
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import chat, conversations, health
from app.config import settings
from app.db.models import Base
from app.db.session import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure pgvector + tables exist (idempotent). Alembic migrations can replace
    # this in production; create_all keeps local/dev friction-free.
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(engine)

    # Warm the local embedding + reranker models at startup so the FIRST user
    # query is fast, instead of paying the one-time model-load cost on that request.
    try:
        from app.retrieval.embedder import get_embedder
        from app.retrieval.reranker import get_reranker

        get_embedder().embed_query("warmup")
        get_reranker()
    except Exception:  # noqa: BLE001 — warmup is best-effort, never block startup
        pass

    yield


app = FastAPI(title="Indian Legal Assistant API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,  # dev + deployed frontend, from env
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(conversations.router)
app.include_router(chat.router)
