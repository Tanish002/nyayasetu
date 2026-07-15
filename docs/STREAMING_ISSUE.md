# Resolved: browser SSE stream showed no answer (backend was fine all along)

## TL;DR
The chat endpoint streams Server-Sent Events. In the browser, `frontend/lib/api.ts`
never rendered any `delta`/`answer_meta` events — the UI got stuck on "analyzing"
and eventually showed "No response received." The backend was never at fault: it
delivered the complete response on every request. The bug was a **parser
mismatch**: sse-starlette writes SSE frames with `\r\n` (CRLF) line endings, but
the frontend's hand-rolled SSE parser searched for a bare `"\n\n"` frame
separator, which never matches a `\r\n\r\n` blank line. Every single browser
request silently parsed zero events, forever — while `curl` output looked fine
to a human eye because terminals render `\r\n` and `\n` almost identically.

Fixed in `frontend/lib/api.ts`'s `streamChat()`: normalize `\r\n` → `\n` on the
buffered text before frame-splitting.

## How this was found
Earlier hypotheses (HF/Cloudflare edge gzip-compressing or buffering the SSE
response for browser requests) were tested directly and **disproven**:
- `curl`/Python `urllib` with `Accept-Encoding: gzip, br, zstd` (mimicking a
  browser) still delivered the full incremental stream, no `Content-Encoding`
  header appeared, and per-chunk arrival timing was identical to the no-gzip case.
- `curl --http2` with a matching `Origin` header (exact CORS preflight browsers
  send) also delivered the full stream with correct `access-control-allow-origin`
  / `access-control-allow-credentials` headers.
- A raw `fetch()` call executed directly in a real Chromium tab (via the
  Preview tool, against the actual deployed HF backend) reliably received the
  full stream too — ruling out network/edge/CORS/HTTP-version issues entirely.

The real symptom only showed up when the **app's own code** (`frontend/app/page.tsx`
+ `frontend/lib/api.ts`) consumed the response. Byte-level instrumentation of
`response.body.getReader().read()` (wrapping `window.fetch` to log every chunk)
showed the browser receiving hundreds of bytes of well-formed data per request —
followed by a clean stream close — yet the app's frame parser never fired a
single `event`/`data` callback. Dumping the raw byte codes of the first chunk
confirmed line separators of `13, 10` (`\r\n`), not `10, 10` (`\n\n`):
```
event: conversation\r\ndata: {"conversation_id": 110}\r\n\r\nevent...
```
`buffer.indexOf("\n\n")` in `parseFrame`'s caller never matches that, so the
async generator's `while` loop just kept buffering until the reader reported
`done`, and `send()` in `page.tsx` fell through to its "No response received"
fallback — matching the exact reported symptom.

(Note: Chrome's Network panel shows `(failed) net::ERR_ABORTED` for **any**
request whose body is consumed via a manually-drained `ReadableStream` reader —
including fully successful ones. It's a DevTools cosmetic quirk for
stream-consumed fetches, not a real signal. Don't use it to diagnose this class
of bug; use response-body byte inspection instead.)

## The fix
`frontend/lib/api.ts`, in `streamChat()`:
```ts
buffer += decoder.decode(value, { stream: true });
buffer = buffer.replace(/\r\n/g, "\n"); // <-- added
let sep: number;
while ((sep = buffer.indexOf("\n\n")) !== -1) { ... }
```
Normalizing on the whole buffer (not just the newly decoded chunk) matters
because a `\r\n` pair can land split across two separate `read()` calls.

Verified via ~7 real trials in a Chromium browser (Preview tool) against the
live deployed backend post-fix: all succeeded with live incremental rendering
(citations, streaming text, clarify flows). Pre-fix, roughly half of naive UI
trials failed outright with "No response received" (the other half were
masked by the existing `recoverFromServer()` poll fallback rendering the
persisted final answer after the live stream silently produced nothing).

## Stack & hosting (unchanged)
- Backend: FastAPI + PydanticAI, on Hugging Face Spaces (Docker) →
  `https://tanish002-nyayasetu-backend.hf.space`
- Frontend: Next.js 16 on Vercel → `https://nyayasetu-beige.vercel.app`
- DB: Neon Postgres + pgvector. LLM: Groq.
- Repo (public): `https://github.com/Tanish002/nyayasetu`

## If a similar issue resurfaces
Don't reach for compression/buffering headers or a transport rewrite (polling)
first — verify what bytes the browser's `ReadableStream` reader actually
receives (wrap `window.fetch`/`getReader` to log chunk contents/lengths) before
assuming a network-layer cause. `curl -N` output can visually hide `\r\n` vs
`\n` differences that a strict-substring JS parser cares about.
