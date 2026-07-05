# Architecture

Deep dive into how NyayaSetu is designed. For the high-level pitch and setup, see
the [root README](../README.md).

---

## 1. Design principles

1. **Grounded or silent.** The model may only use retrieved sources, and every
   citation is verified. An unbacked answer is a bug, not a feature.
2. **Deterministic where it matters.** Routing and slot-filling are structured and
   temperature-0, so behaviour is reproducible — not "hope the LLM asks".
3. **Right-sized multi-agent.** Real agent hand-offs where they add value; not five
   near-identical agents for show. (See §9.)
4. **Provider-agnostic.** The LLM is a config string. Retrieval, embeddings, and
   reranking are independent of the LLM entirely.
5. **Measured.** Retrieval has an eval harness; claims are backed by numbers.

---

## 2. Request lifecycle

A single chat turn (`POST /api/chat`) flows:

```
Client ──SSE──▶ FastAPI ──▶ chat service ──▶ orchestrator
                                              │
                     classify (LLM, cheap) ───┤
                                              ├─▶ slot-filling gate ──▶ clarify (stop)
                                              │
                                              └─▶ fan-out
                                                    ├─▶ Legal QA agent ──▶ retrieval ──▶ verify
                                                    └─▶ Drafting agent ──▶ generate
                                                          │
                                                          └─▶ synthesize ──▶ AssistantTurn
```

The chat service ([`app/services/chat.py`](../backend/app/services/chat.py)) is a
generator of Server-Sent Events. It persists the turn and emits, in order:
`conversation → status(…) → (clarify | turn | message) → done`.

---

## 3. The orchestrator

[`app/agents/orchestrator.py`](../backend/app/agents/orchestrator.py). Split into
two pure steps so callers can persist state between them without a second LLM call:

### `classify(question, known_facts, history) → OrchestratorPlan`

One cheap LLM call (fast model, temperature 0) returns a typed plan:

```python
class OrchestratorPlan(BaseModel):
    intents: list[Intent]                 # rights|research|procedure|eligibility|drafting|smalltalk
    jurisdiction_state: str | None        # extracted state/UT, if any
    jurisdiction_sensitive: bool          # does the answer depend on the state?
    clarifying_questions: list[str]       # situational facts that would change the answer
    rationale: str
```

The prompt includes `KNOWN FACTS` and recent history, so the classifier never
re-asks something already answered — this is what makes the clarifying loop
**terminate**.

### `route(session, question, plan, known_facts, history, ask_situational) → OrchestratorResult`

Pure routing (no classification). It:

1. **Gathers clarifications from every agent first.** The jurisdiction gate adds
   "which state?" when the answer is state-dependent and unknown; the drafting
   agent contributes its missing required fields. They're asked **once**, together.
2. **Applies the slot-filling gate.** If any questions remain → return
   `ClarifyingQuestions` and stop. No agent runs.
3. **Fans out.** Runs the QA agent and/or drafting agent, then synthesizes.

Result is a typed union so the API and UI must handle each case:

```python
OrchestratorResult = ClarifyingQuestions | AssistantTurn | MessageResponse
```

### Terminating the clarifying loop

Two mechanisms prevent an infinite "ask more questions" loop:

- **Deterministic gates self-terminate**: once the state is known and drafting's
  required fields are filled, the gate passes.
- **Open-ended situational questions are one-shot**: `ask_situational` is true only
  on the first turn (tracked via a `_clarified` flag in conversation memory), so
  the classifier's free-form follow-ups are asked at most once.

---

## 4. The agents

### Legal QA agent — [`app/agents/legal_qa.py`](../backend/app/agents/legal_qa.py)

Serves the `rights / research / procedure / eligibility` intents. Flow:

1. Retrieve top-k sources via the hybrid pipeline (filtered by jurisdiction).
2. Ask the LLM for a structured `LegalAnswer`, grounded **only** in those sources.
3. **Verify citations** (§5).
4. Assemble the 6-part `FinalAnswer`: direct answer, explanation, relevant laws,
   exceptions, citations, disclaimer — plus `grounded` and `dropped_citations`.

> A single grounded QA agent currently serves all four QA intents with one prompt.
> Per-persona prompt specialization is a deliberate, documented next step — the
> routing already distinguishes the intents.

### Drafting agent — [`app/agents/drafting.py`](../backend/app/agents/drafting.py)

Generative, with its own slot-filling ("never assume information"). Two phases:

- **Preflight** (cheap): extract `doc_type` + fields, compute missing **required
  fields** from a registry → clarifying questions.
- **Generate** (only once all fields are present): write the document, using
  `[placeholders]` for anything standard that wasn't supplied, and **never**
  inventing facts.

Required-field registry ([`app/schemas/drafting.py`](../backend/app/schemas/drafting.py))
declares, per document type (RTI, consumer complaint, legal notice), exactly what
must be known before drafting.

### Synthesizer

For multi-agent turns (answer **and** document), a deterministic template writes a
one-line framing — no extra LLM call, which keeps request count (and latency) down.

### Agent communication

Agents never exchange free-form strings. Everything is a typed Pydantic model:
`OrchestratorPlan`, `LegalAnswer`/`FinalAnswer`, `DraftExtraction`/`DraftedDocument`,
`AssistantTurn`. This makes hand-offs inspectable and the whole graph traceable.

---

## 5. Citation verification (anti-hallucination)

The core integrity mechanism, in
[`legal_qa._verify_citations`](../backend/app/agents/legal_qa.py):

1. The retrieved chunks are indexed by `(source_slug, base_section_ref)`.
2. Each citation the model emits is normalized (`"S. 207 (1)"` → `"S. 207"`) and
   looked up in that index.
3. **Matched** citations are kept and rendered with their source URL.
4. **Unmatched** citations (sections that weren't retrieved — i.e. the model made
   them up) are moved to `dropped_citations` and never shown.
5. If no citation survives, `grounded = false`; the UI shows a "not found in
   sources" badge instead of a confident answer.

The model literally cannot make the system display a section that isn't in the
corpus.

---

## 6. Retrieval pipeline

### Ingestion (offline) — [`ingestion/`](../backend/ingestion/)

`sources.py` (raw JSON schema) → `chunker.py` (structure-aware) → `loader.py`
(embed + index) → `run.py` (CLI).

- **Structure-aware chunking**: one Section/Article = one chunk, carrying its full
  `hierarchy_path`. Over-long sections split on sub-clause boundaries, keeping the
  same citation ref.
- Each chunk stores a **dense embedding** (BGE, 768d) *and* a **`tsvector`** for
  keyword search — hybrid retrieval is baked into the schema.

### Query time — [`app/retrieval/retriever.py`](../backend/app/retrieval/retriever.py)

1. **Dense**: pgvector cosine ANN (HNSW index).
2. **Keyword**: Postgres full-text (`tsv @@ websearch_to_tsquery`).
3. **Fuse**: Reciprocal Rank Fusion (rank-based, no score calibration needed).
4. **Filter**: jurisdiction (`central` + user's state) and `repealed = false`, in SQL.
5. **Rerank**: a cross-encoder scores each candidate against the query and returns
   the final top-k. Graceful fallback to fusion order if the model can't load.

Why hybrid: legal users type both paraphrases and exact tokens ("Section 207",
act names). Pure vector search misses the tokens; pure keyword misses the meaning.

---

## 7. Data model

Postgres + pgvector. Corpus tables and conversation tables in one database.

| Table | Purpose | Notable columns |
|---|---|---|
| `legal_sources` | one row per Act/Constitution/judgment | `source_id`, `jurisdiction`, `repealed` |
| `chunks` | retrievable units | `embedding vector(768)` (HNSW), `tsv` (GIN), `hierarchy_path`, `jurisdiction` |
| `conversations` | a chat thread | `context JSONB` — the cross-turn memory (slots like `state`) |
| `messages` | user/assistant turns | `meta JSONB` — the structured result payload |

**Conversation memory**: extracted state and control flags accumulate in
`conversations.context`. So *"I live in Karnataka."* on one turn is remembered, and
a later *"what are my tenant rights?"* uses it without re-asking. Control flags are
prefixed `_` and filtered out before being passed to agents.

---

## 8. API & streaming

[`app/api/`](../backend/app/api/)

| Endpoint | Purpose |
|---|---|
| `POST /api/chat` | Main turn. Streams SSE events. |
| `GET /api/conversations` | List threads. |
| `POST /api/conversations` | Create a thread. |
| `GET /api/conversations/{id}` | Thread + messages (for rehydration). |
| `GET /health` | Liveness + DB + corpus size. |

**SSE event stream** (`event: <type>` / `data: <json>`):

```
conversation  { conversation_id }
status        { stage }                      # analyzing / searching legal sources / drafting…
clarify       { intents, questions, rationale }
turn          { intents, summary, answer, document }
message       { intents, text }              # small talk
error         { detail }
done          { conversation_id }
```

The agents are synchronous (PydanticAI `run_sync` + sync SQLAlchemy), so each turn
runs in a worker thread and its events are forwarded to the SSE stream, keeping the
event loop unblocked. All DB writes in a turn are batched into a **single commit**
to minimize round-trips to a remote database.

---

## 9. Key design decisions

**Why not five fully separate agents?** Rights/Research/Procedure/Eligibility are
the same capability — retrieve, reason, cite — differing only by prompt and output
emphasis. Spinning up five independent LLM agents multiplies latency, cost, and
failure modes for no functional gain. The design keeps three *real* agents
(Orchestrator, Legal QA, Drafting) and treats the QA intents as personas of one
agent. This is a more honest demonstration of judgment than agent theatre.

**Why retrieval is a service, not an "agent".** It's deterministic I/O. Making it
an agent would add an LLM call for nothing. The agents *call* it as a tool.

**Why pgvector (not a dedicated vector DB).** At this corpus scale, one Postgres
for app data *and* vectors is simpler, cheaper, and lets vectors JOIN structured
legal metadata. A dedicated store (Qdrant/…) is a later scaling decision, not an
MVP requirement.

**Why the orchestrator also synthesizes.** A router-only orchestrator produces
disjointed multi-agent output. A final synthesis step merges sub-agent results into
one coherent response.

**Why temperature 0 + low reasoning effort.** Routing and grounded extraction are
decision tasks, not creative ones. Determinism makes demos reproducible and
lowers hallucination; disabling model "thinking"/reasoning tokens is the biggest
latency win on a free tier.

---

## 10. Resilience & performance

- **Retry with backoff** on transient LLM errors (429/5xx) —
  [`app/utils/llm.py`](../backend/app/utils/llm.py).
- **Cost/latency tiering**: cheap model for classification/extraction, stronger
  model for answers/drafting.
- **Batched DB commits**: one round-trip per turn.
- **Local embeddings + reranker**: no per-call API cost or latency for retrieval.

Typical warm turn: LLM ~0.5s (Groq) + retrieval ~0.2s + DB round-trips. In
production (backend co-located with the database) a full turn is well under a
second; the only meaningful local-dev latency is the network hop to a remote DB.

---

## 11. Evaluation methodology

[`evals/`](../backend/evals/). A golden set of realistic questions, each mapped to
the section(s) that must be retrieved. Scored on:

- **Hit@k** — did an expected section appear in the top-k?
- **MRR** — mean reciprocal rank of the first expected section (rewards ranking it
  high).

Run for both `hybrid` and `hybrid + rerank` so the reranker's contribution is
visible. This is the regression net: as the corpus grows, the eval catches drops in
retrieval quality before they reach users.
