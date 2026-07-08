"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Scale } from "lucide-react";
import {
  getConversation,
  listConversations,
  streamChat,
  type Citation,
  type ConversationSummary,
  type DraftedDocument,
  type StoredMessage,
} from "@/lib/api";
import { newId, type UiMessage } from "@/lib/types";
import Sidebar from "@/components/Sidebar";
import ChatMessage from "@/components/ChatMessage";
import Composer from "@/components/Composer";
import AgentStatus from "@/components/AgentStatus";
import ThemeToggle from "@/components/ThemeToggle";

const EXAMPLES = [
  "A traffic police officer stopped me. Can they take my bike keys?",
  "What are my rights if I am arrested?",
  "Explain Article 21 of the Constitution.",
  "Draft an RTI to ask how much my city spent on road repairs.",
];

// Rebuild a UI message from a stored message's meta payload.
function fromStored(m: StoredMessage): UiMessage {
  if (m.role === "user") return { id: String(m.id), role: "user", text: m.content };
  const meta = (m.meta ?? {}) as Record<string, unknown>;
  const intents = (meta.intents as string[]) ?? [];
  const kind = meta.kind as string | undefined;
  if (kind === "clarify")
    return {
      id: String(m.id), role: "assistant", kind: "clarify", intents,
      questions: (meta.questions as string[]) ?? [], rationale: (meta.rationale as string) ?? "",
    };
  if (kind === "message")
    return { id: String(m.id), role: "assistant", kind: "message", intents, text: (meta.text as string) ?? m.content };
  return {
    id: String(m.id), role: "assistant", kind: "answer", intents,
    text: (meta.text as string) ?? m.content, streaming: false,
    citations: (meta.citations as Citation[]) ?? [],
    grounded: (meta.grounded as boolean | null) ?? null,
    disclaimer: (meta.disclaimer as string) ?? "",
    document: (meta.document as DraftedDocument | null) ?? null,
  };
}

export default function Home() {
  const [messages, setMessages] = useState<UiMessage[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [conversationId, setConversationId] = useState<number | null>(null);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  const refreshConversations = useCallback(() => {
    listConversations().then(setConversations).catch(() => {});
  }, []);

  useEffect(refreshConversations, [refreshConversations]);
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, status]);

  function patchAnswer(id: string, patch: (m: Extract<UiMessage, { kind: "answer" }>) => Extract<UiMessage, { kind: "answer" }>) {
    setMessages((prev) =>
      prev.map((m) => (m.id === id && m.role === "assistant" && m.kind === "answer" ? patch(m) : m)),
    );
  }

  // The live stream can drop mid-turn (a silent gap during retrieval / model
  // warm-up lets a proxy cut it), while the backend keeps working and persists the
  // answer. So poll the server a few times; as soon as the assistant reply lands,
  // show it — no need to switch chats.
  async function recoverFromServer(id: number): Promise<boolean> {
    // Poll long enough to cover even a slow drafting turn (~40s).
    for (let attempt = 0; attempt < 20; attempt++) {
      setStatus("reconnecting");
      await new Promise((r) => setTimeout(r, 2000));
      try {
        const detail = await getConversation(id);
        const msgs = detail.messages.map(fromStored);
        if (msgs.length && msgs[msgs.length - 1].role === "assistant") {
          setMessages(msgs);
          return true;
        }
      } catch {
        /* ignore and retry */
      }
    }
    return false;
  }

  async function selectConversation(id: number) {
    if (busy) return;
    const detail = await getConversation(id);
    setConversationId(id);
    setMessages(detail.messages.map(fromStored));
  }

  function newChat() {
    if (busy) return;
    abortRef.current?.abort();
    setConversationId(null);
    setMessages([]);
    setStatus(null);
  }

  async function send(text?: string) {
    const content = (text ?? input).trim();
    if (!content || busy) return;

    setMessages((m) => [...m, { id: newId(), role: "user", text: content }]);
    setInput("");
    setBusy(true);
    setStatus("analyzing");

    const controller = new AbortController();
    abortRef.current = controller;

    let gotResult = false;
    let cid: number | null = conversationId;
    let answerId: string | null = null;

    const ensureAnswer = (streaming: boolean): string => {
      if (answerId) return answerId;
      const id = newId();
      answerId = id;
      setStatus(null);
      setMessages((m) => [
        ...m,
        { id, role: "assistant", kind: "answer", intents: [], text: "", streaming, citations: [], grounded: null, disclaimer: "", document: null },
      ]);
      return id;
    };

    try {
      for await (const evt of streamChat(content, conversationId, controller.signal)) {
        if (evt.type === "conversation") {
          cid = evt.conversation_id;
          setConversationId(cid);
        } else if (evt.type === "status") setStatus(evt.stage);
        else if (evt.type === "clarify") {
          setMessages((m) => [...m, { id: newId(), role: "assistant", kind: "clarify", intents: evt.intents, questions: evt.questions, rationale: evt.rationale }]);
          gotResult = true;
        } else if (evt.type === "message") {
          setMessages((m) => [...m, { id: newId(), role: "assistant", kind: "message", intents: evt.intents, text: evt.text }]);
          gotResult = true;
        } else if (evt.type === "delta") {
          const id = ensureAnswer(true);
          patchAnswer(id, (m) => ({ ...m, text: m.text + evt.text }));
          gotResult = true;
        } else if (evt.type === "answer_meta") {
          const id = ensureAnswer(false);
          patchAnswer(id, (m) => ({ ...m, streaming: false, intents: evt.intents, citations: evt.citations, grounded: evt.grounded, disclaimer: evt.disclaimer }));
          gotResult = true;
        } else if (evt.type === "document") {
          const id = ensureAnswer(false);
          patchAnswer(id, (m) => ({ ...m, streaming: false, document: { doc_type: evt.doc_type, title: evt.title, body: evt.body, disclaimer: evt.disclaimer } }));
          gotResult = true;
        } else if (evt.type === "error") {
          setMessages((m) => [...m, { id: newId(), role: "assistant", kind: "error", detail: evt.detail }]);
          gotResult = true;
        }
      }
      if (!gotResult && !(cid !== null && (await recoverFromServer(cid))))
        setMessages((m) => [...m, { id: newId(), role: "assistant", kind: "error", detail: "No response received — the server may have been waking up. Please try again." }]);
    } catch (err) {
      if ((err as Error).name === "AbortError") {
        // user stopped
      } else if (!(cid !== null && (await recoverFromServer(cid)))) {
        setMessages((m) => [...m, { id: newId(), role: "assistant", kind: "error", detail: (err as Error).message || "Couldn't reach the assistant. Please try again." }]);
      }
    } finally {
      setBusy(false);
      setStatus(null);
      refreshConversations();
    }
  }

  const empty = messages.length === 0;

  return (
    <div className="flex h-screen">
      <Sidebar conversations={conversations} activeId={conversationId} onNew={newChat} onSelect={selectConversation} />

      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-border px-4 py-3">
          <div className="flex items-center gap-2 text-sm font-medium md:hidden">
            <Scale size={18} className="text-accent" /> NyayaSetu
          </div>
          <div className="hidden text-sm text-muted md:block">AI Legal Assistant for Indian Law</div>
          <ThemeToggle />
        </header>

        <div className="flex-1 overflow-y-auto">
          {empty ? (
            <div className="mx-auto flex h-full max-w-2xl flex-col items-center justify-center px-4 text-center">
              <div className="mb-4 flex size-14 items-center justify-center rounded-2xl bg-accent/10 text-accent">
                <Scale size={28} />
              </div>
              <h1 className="text-2xl font-semibold">How can I help with Indian law?</h1>
              <p className="mt-2 text-sm text-muted">
                I explain rights, research laws, outline procedures, and draft documents — grounded in bare acts with
                citations. Educational information, not legal advice.
              </p>
              <div className="mt-6 grid w-full gap-2 sm:grid-cols-2">
                {EXAMPLES.map((ex) => (
                  <button key={ex} onClick={() => send(ex)} className="rounded-xl border border-border bg-surface px-4 py-3 text-left text-sm hover:border-accent">
                    {ex}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="mx-auto max-w-3xl space-y-6 px-4 py-6">
              {messages.map((m) => (
                <ChatMessage key={m.id} message={m} onPickQuestion={(q) => setInput(q)} />
              ))}
              {status && (
                <div className="flex gap-3">
                  <div className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-full bg-accent/10 text-accent">
                    <Scale size={17} />
                  </div>
                  <div className="rounded-2xl rounded-tl-sm border border-border bg-surface px-4 py-3">
                    <AgentStatus stage={status} />
                  </div>
                </div>
              )}
              <div ref={bottomRef} />
            </div>
          )}
        </div>

        <Composer value={input} onChange={setInput} onSend={() => send()} onStop={() => abortRef.current?.abort()} busy={busy} />
      </main>
    </div>
  );
}
