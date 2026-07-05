"""Database engine + session factory.

Sync engine is fine for the ingestion pipeline and early retrieval work; we can
introduce an async engine for the API request path in a later slice.
"""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """FastAPI-style dependency / context helper."""
    with SessionLocal() as session:
        yield session
