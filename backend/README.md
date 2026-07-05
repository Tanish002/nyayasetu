# Backend — NyayaSetu

FastAPI + PydanticAI multi-agent backend. See the
[root README](../README.md) for the project overview and
[docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) for the full design.

## Setup

```bash
uv sync
cp .env.example .env             # set DATABASE_URL and GROQ_API_KEY
uv run python -m ingestion.run   # load the corpus (embeds + indexes into Postgres)
uv run uvicorn app.main:app --port 8000
```

## Layout

```
app/
  agents/       orchestrator, legal_qa, drafting, model factory (provider-agnostic)
  retrieval/    embedder, hybrid retriever (RRF), cross-encoder reranker
  prompts/      versioned system prompts
  schemas/      typed contracts (corpus, retrieval, agents, orchestrator, drafting, api)
  services/     conversation persistence, chat-turn orchestration (SSE events)
  api/          FastAPI routers: chat (SSE), conversations, health
  db/           SQLAlchemy models + session
  utils/        resilient LLM invocation (retry/backoff)
ingestion/      raw sources → structure-aware chunker → loader → CLI
data/sources/   verbatim bare-act JSON
evals/          golden retrieval set + scorer
```

## Common commands

```bash
uv run python -m ingestion.run            # (re)ingest the corpus (idempotent)
uv run python -m evals.run_eval           # retrieval eval: Hit@k + MRR
uv run python -m app.agents.legal_qa      # QA agent smoke test
uv run python -m app.agents.orchestrator  # orchestrator two-turn smoke test
uv run python -m app.agents.drafting      # drafting agent smoke test
```

## Configuration

All config is env-driven via `app/config.py` (typed `pydantic-settings`). The LLM is
provider-agnostic: models are `"provider:model"` strings (`groq:…`, `google:…`,
`anthropic:…`), so switching providers is a config change, not a code change.
