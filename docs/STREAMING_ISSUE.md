# Open bug: browser SSE stream drops mid-turn (backend completes fine)

Hand-off context for solving the streaming issue in a fresh session.

## TL;DR
The chat endpoint streams Server-Sent Events. **In a real browser**, the stream
delivers only the first ~2 events (`conversation`, `status`) and then stops; the
answer never renders live. The **backend completes the turn and persists the
answer** (it shows up if you reload the conversation). Via `curl`/`urllib` the
**full** stream (all `delta` chunks, `answer_meta`, `done`) arrives reliably.
So the failure is browser/edge-specific — NOT the backend logic.

⚠️ This was diagnosed only with curl. The actual browser network behavior
(DevTools) was never inspected — that's the key missing data point.

## Stack & hosting
- Backend: FastAPI + PydanticAI, on **Hugging Face Spaces (Docker)** →
  `https://tanish002-nyayasetu-backend.hf.space`
- Frontend: Next.js 16 on **Vercel** → `https://nyayasetu-beige.vercel.app`
- DB: Neon Postgres + pgvector. LLM: Groq (`openai/gpt-oss-120b/20b`).
- Repo (public): `https://github.com/Tanish002/nyayasetu`

## SSE protocol (POST /api/chat, streams `text/event-stream`)
Event types in order: `conversation` → `status`(analyzing) → `status`(searching) →
`delta`(many, the answer text) → `answer_meta`(citations/grounded/disclaimer) →
`done`. Also `clarify` / `message` for those turn types, `error` on failure.
sse-starlette also emits `: ping` keep-alive comments.

## Exact symptom
- Browser `fetch` to `/api/chat` gets `conversation` + `status`, then the
  ReadableStream ends (reader `done`) with no `delta`/`answer_meta`.
- Frontend then shows "No response received" (or, with the recovery poll,
  "Reconnecting…" then the answer once it's persisted).
- `curl -N` to the same endpoint receives every event, including all deltas.
- There is a **~3-5s silent gap** between `status`(searching) and the first
  `delta` (retrieval + the model's time-to-first-token).

## Relevant code
- `backend/app/api/chat.py` — SSE endpoint. `EventSourceResponse(event_stream(), ping=3)`.
- `backend/app/services/chat.py` — `stream_turn()` async generator yielding (event, payload).
- `backend/app/agents/legal_qa_stream.py` — `stream_answer()` (async; `agent.run_stream()` → `delta`s).
- `backend/app/main.py` — FastAPI app + CORS (allow_origins from `CORS_ORIGINS` env).
- `frontend/lib/api.ts` — `streamChat()` reads `res.body.getReader()`, splits SSE frames on `\n\n`.
- `frontend/app/page.tsx` — `send()` consumes events; `recoverFromServer()` polls the
  conversation for up to ~40s if the stream yields nothing.

## What was already tried
- Made streaming truly incremental (was batching all events at the end). ✅ works in curl.
- `ping=3` keep-alive so the connection isn't silent during the gap. ✅ ping fires (curl).
- Frontend auto-recovery: poll `GET /api/conversations/{id}` up to ~40s and show the
  persisted answer if the live stream fails. (Fallback; makes the answer appear but not "live".)
- None confirmed in a real browser.

## Leading hypotheses (most likely first)
1. **HF/Cloudflare edge compresses or buffers the SSE for browser requests.**
   Browsers send `Accept-Encoding: gzip, br`; curl does not. gzip/buffering breaks
   incremental SSE delivery. This best explains "curl works, browser doesn't."
2. Proxy idle/response timeout cutting the browser↔edge side (origin pings may not
   reach the browser through the edge buffer).
3. HF Spaces may not reliably support long-lived browser SSE.

## Recommended next steps
1. **Get the missing data:** open the site in Chrome → DevTools → Network → send a
   message → click the `/api/chat` request. Check:
   - Response headers: `Content-Encoding`, `X-Accel-Buffering`, `Content-Type`.
   - The EventStream/Response tab: which events actually arrive, and when.
   This disambiguates the hypotheses.
2. **Try anti-buffering/compression headers** on the SSE response in `chat.py`:
   `Cache-Control: no-cache, no-transform`, `X-Accel-Buffering: no`, and ensure the
   response is NOT gzip'd (no compression middleware; consider `Content-Encoding: identity`).
   Confirm in DevTools that `Content-Encoding` is not gzip.
3. **If SSE stays unreliable on HF**, switch the transport from SSE to
   **request + polling**: `POST /api/chat` returns a message id immediately; the
   backend processes in the background and writes incremental text to the DB (or a
   store); the frontend polls `GET /api/messages/{id}` for the growing text. This is
   robust on constrained/proxied hosts and keeps the typewriter UX.
4. Alternatively host the backend somewhere known-good for SSE (Render/Railway/Fly) —
   but those effectively need a card; HF was chosen because it's free/no-card.

## How to reproduce
- Browser: open the Vercel URL, send "Explain Article 21 of the Constitution." →
  observe blank/no-live-answer.
- curl (works, for contrast):
  `curl -sN -X POST https://tanish002-nyayasetu-backend.hf.space/api/chat -H 'Content-Type: application/json' -H 'X-Client-Id: t' -d '{"message":"Explain Article 21 of the Constitution."}'`
