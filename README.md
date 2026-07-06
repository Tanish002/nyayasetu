# NyayaSetu — AI Legal Assistant for Indian Law

> An educational, **citation-grounded** legal assistant for Indian law, built as a
> **multi-agent** system with retrieval-augmented generation. It explains your
> rights, researches statutes, walks through procedures, checks eligibility, and
> drafts documents — always citing the underlying bare-act provisions, and
> refusing to answer when the law isn't in its sources.

**🔗 Live demo:** [nyayasetu-beige.vercel.app](https://nyayasetu-beige.vercel.app)
&nbsp;·&nbsp; API: [Hugging Face Space](https://huggingface.co/spaces/Tanish002/nyayasetu-backend)

> ℹ️ The backend runs on a free Hugging Face Space that **sleeps after ~48h idle** —
> the first request may take a few seconds to wake it, then it's responsive.

**This is not an AI lawyer.** Every response is educational information, not legal
advice, and carries a disclaimer. The whole point of the architecture is to make
the model *grounded and honest*: it cites real provisions and says "I don't know"
rather than inventing law.

---

## Why this project exists

Most "AI legal" demos are a system prompt wrapped around a chatbot — they
hallucinate fake sections and confidently give wrong answers. This project is the
opposite: an exercise in **AI engineering discipline** around a hard domain.

It demonstrates:

- **Multi-agent orchestration** — an orchestrator that classifies intent, fills
  missing slots, and fans work out to specialist agents, then synthesizes.
- **Retrieval-augmented generation** done properly — hybrid search + reranking
  over a structured legal corpus, with an **evaluation harness** to prove it works.
- **Anti-hallucination by construction** — a citation-verification gate that
  *strips* any citation the model can't back with a retrieved source.
- **Production-shaped architecture** — clean modular backend, streaming API,
  persistent conversation memory, provider-agnostic LLM layer.
- **A polished, real frontend** — not a Streamlit toy; a ChatGPT-style Next.js app.

---

## Architecture at a glance

```mermaid
flowchart TB
  subgraph Client["Frontend — Next.js 16 / React 19"]
    UI[Chat UI · streaming · citation cards · document viewer]
  end

  UI -- "POST /api/chat (SSE)" --> API["FastAPI"]

  subgraph Backend["Backend — FastAPI + PydanticAI"]
    API --> ORCH["Orchestrator Agent<br/>classify · slot-fill · fan-out · synthesize"]
    ORCH --> QA["Legal QA Agent<br/>rights · research · procedure · eligibility"]
    ORCH --> DRAFT["Drafting Agent<br/>notice · complaint · RTI"]
    QA --> RET["Retrieval Service<br/>hybrid + rerank"]
    QA --> GATE["Citation Verification Gate"]
  end

  RET --> PG[("Postgres + pgvector<br/>(Neon)")]
  ORCH -.-> LLM[("Groq — GPT-OSS")]
  QA -.-> LLM
  DRAFT -.-> LLM
```

See **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** for the full design:
orchestration workflow, agent contracts, retrieval pipeline, data model, and API.

---

## The multi-agent flow

Every turn runs through the orchestrator, which decides what's needed *before*
any answer is attempted — the "ask clarifying questions first" behaviour:

```mermaid
flowchart TB
  U["User message"] --> C{"Classifier<br/>intents + jurisdiction + slots"}
  C -->|"missing info"| Q["Clarifying questions<br/>(no agent runs yet)"]
  C -->|"ready"| F["Fan-out to needed agents"]
  F --> QA["Legal QA Agent<br/>retrieve → answer → verify citations"]
  F --> D["Drafting Agent<br/>required-field slot-fill → generate"]
  QA --> S["Synthesize"]
  D --> S
  S --> R["6-part answer + / or drafted document"]
```

**Example** — *"I want to sue Flipkart for a defective phone"* classifies as
`procedure + drafting`, collects the complaint's required fields, then runs the QA
agent (grounded in the Consumer Protection Act) **and** the drafting agent (a
consumer complaint) in one turn, and synthesizes them.

**Example** — *"A traffic cop stopped me, can they take my keys?"* is
jurisdiction-sensitive, so it asks *which state? was there an accident? was the
vehicle seized?* before answering with the Motor Vehicles Act.

---

## Retrieval pipeline (RAG)

Legal queries mix meaning (*"can they take my keys"*) with exact tokens
(*"Section 207"*), so retrieval is **hybrid** and structure-aware:

```mermaid
flowchart LR
  subgraph Ingest["Offline ingestion"]
    J["Bare-act JSON<br/>(verbatim, sourced)"] --> CH["Structure-aware chunker<br/>(one section = one chunk)"]
    CH --> EM["BGE embeddings"]
    CH --> TS["Postgres tsvector"]
  end
  EM --> DB[("pgvector")]
  TS --> DB
  subgraph Q["Query time"]
    QRY["Query"] --> HY["Hybrid: dense (cosine) + keyword (BM25)"]
    HY --> RRF["Reciprocal Rank Fusion"]
    RRF --> RR["Cross-encoder rerank"]
    RR --> TOP["Top-k chunks + citations"]
  end
  DB --> HY
```

Every chunk carries its full hierarchy path (`Act > Chapter > Section`),
jurisdiction, and validity flags, so citations render precisely and retrieval can
filter by state.

### The anti-hallucination gate

The model is only allowed to cite the sources it was given. After it answers,
every citation it emits is checked against the chunks actually retrieved:

- ✅ matches a retrieved source → shown, and the answer is marked **grounded**
- ❌ no match (e.g. an invented "Section 999") → **stripped** into
  `dropped_citations`, never shown to the user

If nothing survives, `grounded = false` and the UI shows a "not found in sources"
badge instead of a confident-but-wrong answer.

---

## Tech stack (and why)

| Layer | Choice | Why |
|---|---|---|
| Frontend | **Next.js 16 (App Router), React 19, TypeScript, Tailwind v4** | Modern, streaming-friendly, polished |
| Backend | **Python 3.12, FastAPI** | Async, typed, great for streaming SSE |
| Agents | **PydanticAI** | Typed agents, tool/hand-off, structured outputs, provider-agnostic |
| LLM | **Groq — `openai/gpt-oss-120b` + `gpt-oss-20b`** | Fast (~0.5s/call) on a generous free tier; swappable to Gemini/Claude |
| Embeddings | **BGE-base-en-v1.5 (768d)** via `fastembed` | Strong, local, no API key/cost |
| Reranker | **cross-encoder (MiniLM)** via `fastembed` | Precision lift on legal text, local |
| Vector store | **pgvector** in **Postgres (Neon)** | One database for app data *and* vectors — no extra infra |
| Streaming | **SSE** (`sse-starlette`) | Progressive agent-status + result events |

The LLM layer is **provider-agnostic** (`provider:model` strings) — switching to
Gemini or Claude is a config change, not a code change.

---

## Corpus

A deliberately **narrow, high-quality** vertical (depth over breadth), with
**verbatim** bare-act text sourced from India Code / Indian Kanoon:

- **Motor Vehicles Act, 1988** — traffic stops, seizure, drunk driving
- **Constitution of India** — Articles 20, 21, 22 (arrest & liberty)
- **Consumer Protection Act, 2019** — consumer disputes, filing, reliefs, limitation
- **RTI Act, 2005** — requesting information, timelines, exemptions, appeal

The ingestion pipeline (`ingestion/run.py`) makes adding more acts trivial.

---

## Evaluation

Retrieval quality is **measured**, not assumed — a golden set of realistic
questions with expected citations, scored on Hit@k and MRR:

```
uv run python -m evals.run_eval
```

| Config | Hit@5 | MRR |
|---|---|---|
| hybrid (fusion only) | 100% | 0.905 |
| hybrid + **rerank** | 100% | **0.965** |

The reranker measurably improves ranking (e.g. a consumer-jurisdiction query moves
rank 5 → rank 1) — exactly the kind of claim a portfolio project should be able to
back with numbers.

---

## Project structure

```
legal-assistant/
├── backend/
│   ├── app/
│   │   ├── agents/       # orchestrator, legal_qa, drafting, model factory
│   │   ├── retrieval/    # embedder, hybrid retriever, reranker
│   │   ├── prompts/      # versioned system prompts
│   │   ├── schemas/      # Pydantic contracts (corpus, retrieval, agents, api)
│   │   ├── services/     # conversation persistence, chat turn orchestration
│   │   ├── api/          # FastAPI routers (chat SSE, conversations, health)
│   │   ├── db/           # SQLAlchemy models + session
│   │   └── utils/        # resilient LLM invocation (retry/backoff)
│   ├── ingestion/        # sources → chunker → loader → CLI
│   ├── data/sources/     # verbatim bare-act JSON
│   └── evals/            # golden set + scorer
└── frontend/
    ├── app/              # Next.js App Router
    ├── components/       # chat, answer, citations, document, sidebar…
    └── lib/              # typed API client + SSE parser
```

---

## Getting started

**Prerequisites:** Python 3.12 + [uv](https://docs.astral.sh/uv/), Node 20+, a
Postgres database (e.g. a free [Neon](https://neon.tech) project), and a free
[Groq API key](https://console.groq.com/keys).

### Backend

```bash
cd backend
uv sync
cp .env.example .env            # set DATABASE_URL and GROQ_API_KEY
uv run python -m ingestion.run  # load the corpus (embeds + indexes)
uv run uvicorn app.main:app --port 8000
```

### Frontend

```bash
cd frontend
npm install
echo "NEXT_PUBLIC_API_BASE=http://localhost:8000" > .env.local
npm run dev                     # http://localhost:3000
```

### Evaluate retrieval

```bash
cd backend && uv run python -m evals.run_eval
```

---

## Safety & scope

- Every answer is **educational information, not legal advice**, and says so.
- The assistant never guarantees outcomes, predicts court decisions, or assists
  with illegal activity.
- It **grounds answers in cited sources** and states uncertainty when the law
  isn't in its corpus.
- Drafted documents are starting points to review and edit, not filed instruments.

---

## Roadmap

- Per-persona QA prompts (rights vs research vs procedure vs eligibility)
- Expand the corpus (IPC/BNS, tenancy, cyber-law) + landmark judgments
- Authentication (Clerk) + per-user conversation history
- Token-level answer streaming
- Answer-quality eval (LLM-as-judge for groundedness/citation accuracy)
- Deployment (Vercel + Render/Fly + Neon)

---

## License

Educational / portfolio project. Bare-act text is sourced from public government
records (India Code) and Indian Kanoon; verify against official sources before any
real-world use.
