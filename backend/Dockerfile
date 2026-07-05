# Backend image — FastAPI + PydanticAI, with the local embedding/reranker models
# baked in so there's no cold-start download at runtime.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /app

# onnxruntime (used by fastembed) needs libgomp1.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    FASTEMBED_CACHE_PATH=/app/.fastembed_cache

# Install dependencies first (cached layer) — no dev deps in prod.
COPY pyproject.toml uv.lock* ./
RUN uv sync --no-dev --no-install-project

# App code.
COPY . .
RUN uv sync --no-dev

# Pre-download the embedding + reranker models into the image.
RUN uv run python -c "\
from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-base-en-v1.5'); \
from fastembed.rerank.cross_encoder import TextCrossEncoder; TextCrossEncoder('Xenova/ms-marco-MiniLM-L-6-v2')"

EXPOSE 8000

# Bind to the platform-provided $PORT (Render/Fly set this), default 8000 locally.
CMD ["sh", "-c", "uv run uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
