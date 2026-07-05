"""Ingestion CLI: read raw source JSON files, chunk, embed, load into Postgres.

Usage:
    uv run python -m ingestion.run                 # ingest all data/sources/*.json
    uv run python -m ingestion.run data/sources/mv_act_1988.json
"""

from __future__ import annotations

import sys
from pathlib import Path

from app.db.session import SessionLocal
from ingestion.chunker import chunk_source
from ingestion.loader import load_source
from ingestion.sources import load_raw_source

SOURCES_DIR = Path(__file__).resolve().parent.parent / "data" / "sources"


def main(argv: list[str]) -> None:
    paths = [Path(p) for p in argv] if argv else sorted(SOURCES_DIR.glob("*.json"))
    if not paths:
        print(f"No source files found in {SOURCES_DIR}")
        return

    with SessionLocal() as session:
        total = 0
        for path in paths:
            raw = load_raw_source(path)
            parsed = chunk_source(raw)
            n = load_source(session, parsed)
            total += n
            print(f"  ✓ {raw.source_id:24s} {n:3d} chunks  ({raw.title})")
        print(f"\nIngested {total} chunks from {len(paths)} source(s).")


if __name__ == "__main__":
    main(sys.argv[1:])
