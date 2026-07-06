// Typed client for the Legal Assistant backend.
// The chat endpoint streams Server-Sent Events over a POST, which the native
// EventSource API can't do — so we read the fetch body stream and parse SSE
// frames ourselves.

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

// ---- Domain types (mirror the backend Pydantic models) ----

export interface Citation {
  source_slug: string;
  title: string;
  section_ref: string;
  hierarchy_path: string;
  source_url: string | null;
}

export interface LawRef {
  statute: string;
  section: string;
}

export interface FinalAnswer {
  direct_answer: string;
  explanation: string;
  relevant_laws: LawRef[];
  exceptions: string[];
  citations: Citation[];
  disclaimer: string;
  dropped_citations: { source_slug: string; section_ref: string }[];
  grounded: boolean;
}

export interface DraftedDocument {
  doc_type: string;
  title: string;
  body: string;
  disclaimer: string;
}

// ---- Streaming events (discriminated union) ----

export type ChatEvent =
  | { type: "conversation"; conversation_id: number }
  | { type: "status"; stage: string }
  | { type: "clarify"; intents: string[]; questions: string[]; rationale: string }
  | {
      type: "turn";
      intents: string[];
      summary: string | null;
      answer: FinalAnswer | null;
      document: DraftedDocument | null;
    }
  | { type: "message"; intents: string[]; text: string }
  | { type: "error"; detail: string }
  | { type: "done"; conversation_id: number };

export interface ConversationSummary {
  id: number;
  title: string;
  context: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

// ---- REST helpers ----

export interface StoredMessage {
  id: number;
  role: string;
  content: string;
  meta: Record<string, unknown> | null;
  created_at: string;
}

export interface ConversationDetail extends ConversationSummary {
  messages: StoredMessage[];
}

export async function listConversations(): Promise<ConversationSummary[]> {
  const res = await fetch(`${API_BASE}/api/conversations`, { cache: "no-store" });
  if (!res.ok) throw new Error("failed to list conversations");
  return res.json();
}

export async function getConversation(id: number): Promise<ConversationDetail> {
  const res = await fetch(`${API_BASE}/api/conversations/${id}`, { cache: "no-store" });
  if (!res.ok) throw new Error("failed to load conversation");
  return res.json();
}

// ---- SSE streaming ----

/**
 * POST a message and yield parsed events as they stream in.
 * `signal` lets the caller abort an in-flight turn.
 */
export async function* streamChat(
  message: string,
  conversationId: number | null,
  signal?: AbortSignal,
): AsyncGenerator<ChatEvent> {
  const res = await fetch(`${API_BASE}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, conversation_id: conversationId }),
    signal,
  });

  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new Error(`Backend error ${res.status}. ${body.slice(0, 140)}`.trim());
  }
  // During a cold start / restart the backend (or its host) can return an HTML
  // "starting" page instead of an event stream — surface that clearly.
  const contentType = res.headers.get("content-type") ?? "";
  if (!res.body || !contentType.includes("text/event-stream")) {
    throw new Error(
      "The server isn't ready yet — it may be waking up from sleep. Please try again in a few seconds.",
    );
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    // SSE frames are separated by a blank line.
    let sep: number;
    while ((sep = buffer.indexOf("\n\n")) !== -1) {
      const frame = buffer.slice(0, sep);
      buffer = buffer.slice(sep + 2);
      const evt = parseFrame(frame);
      if (evt) yield evt;
    }
  }
}

function parseFrame(frame: string): ChatEvent | null {
  let event = "message";
  const dataLines: string[] = [];

  for (const line of frame.split("\n")) {
    if (line.startsWith(":")) continue; // keep-alive ping comment
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
  }

  if (dataLines.length === 0) return null;
  const data = JSON.parse(dataLines.join("\n"));
  return { type: event, ...data } as ChatEvent;
}
