"""SQLAlchemy models for the corpus (Slice 1).

Two tables:
  legal_sources  — one row per Act / Constitution / judgment (document metadata)
  chunks         — retrievable units with a pgvector embedding + full-text tsv

The chunk row carries both the dense `embedding` (semantic search) and a
`tsv` full-text column (keyword search) so we can do HYBRID retrieval — vital
for legal queries that mix meaning ("can they take my keys") with exact tokens
("Section 207"). Conversation/message/user tables come in a later slice.
"""

from __future__ import annotations

from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.config import settings


class Base(DeclarativeBase):
    pass


class LegalSource(Base):
    __tablename__ = "legal_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    title: Mapped[str] = mapped_column(Text)
    doc_type: Mapped[str] = mapped_column(String(32))
    jurisdiction: Mapped[str] = mapped_column(String(32), default="central")
    act_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    repealed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    chunks: Mapped[list["Chunk"]] = relationship(back_populates="source")


class Chunk(Base):
    __tablename__ = "chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("legal_sources.id"), index=True)

    section_ref: Mapped[str] = mapped_column(String(128))
    hierarchy_path: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)

    # Denormalized filters (mirror the parent source for fast WHERE clauses).
    jurisdiction: Mapped[str] = mapped_column(String(32), default="central", index=True)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    repealed: Mapped[bool] = mapped_column(Boolean, default=False, index=True)

    # Dense semantic vector. Dimension is config-driven and MUST match the
    # embedding model (bge-base-en-v1.5 = 768).
    embedding: Mapped[list[float]] = mapped_column(Vector(settings.embedding_dim))

    # Full-text search vector (populated at ingestion from `content`).
    tsv: Mapped[str | None] = mapped_column(TSVECTOR, nullable=True)

    source: Mapped["LegalSource"] = relationship(back_populates="chunks")

    __table_args__ = (
        # HNSW index for fast approximate nearest-neighbour (cosine).
        Index(
            "ix_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        # GIN index for the keyword side of hybrid search.
        Index("ix_chunks_tsv", "tsv", postgresql_using="gin"),
    )


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # user_id is nullable for now; auth arrives in a later slice.
    user_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    title: Mapped[str] = mapped_column(Text, default="New conversation")
    # Accumulated slots/facts (e.g. {"state": "Karnataka"}) — the cross-turn memory
    # that lets clarifying answers persist so we don't re-ask them.
    context: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation", order_by="Message.id", cascade="all, delete-orphan"
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id"), index=True
    )
    role: Mapped[str] = mapped_column(String(16))  # "user" | "assistant"
    content: Mapped[str] = mapped_column(Text)
    # Structured payload: intents, result kind, citations, clarifying questions.
    meta: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")
