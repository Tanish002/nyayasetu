import { Scale, TriangleAlert } from "lucide-react";
import type { UiMessage } from "@/lib/types";
import AnswerView from "./AnswerView";
import DocumentCard from "./DocumentCard";
import ClarifyCard from "./ClarifyCard";

const INTENT_LABELS: Record<string, string> = {
  rights: "Rights",
  research: "Research",
  procedure: "Procedure",
  eligibility: "Eligibility",
  drafting: "Drafting",
  smalltalk: "Chat",
};

function IntentChips({ intents }: { intents: string[] }) {
  const shown = intents.filter((i) => i !== "smalltalk");
  if (shown.length === 0) return null;
  return (
    <div className="mb-2 flex flex-wrap gap-1">
      {shown.map((i) => (
        <span
          key={i}
          className="rounded-full bg-accent/10 px-2 py-0.5 text-[11px] font-medium text-accent"
        >
          {INTENT_LABELS[i] ?? i} agent
        </span>
      ))}
    </div>
  );
}

export default function ChatMessage({
  message,
  onPickQuestion,
}: {
  message: UiMessage;
  onPickQuestion?: (q: string) => void;
}) {
  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-accent px-4 py-2.5 text-[15px] text-white">
          {message.text}
        </div>
      </div>
    );
  }

  return (
    <div className="flex gap-3">
      <div className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-full bg-accent/10 text-accent">
        <Scale size={17} />
      </div>
      <div className="min-w-0 flex-1 rounded-2xl rounded-tl-sm border border-border bg-surface px-4 py-3">
        {message.kind === "turn" && (
          <>
            <IntentChips intents={message.intents} />
            {message.summary && (
              <p className="mb-3 text-[15px] leading-relaxed text-muted">{message.summary}</p>
            )}
            {message.answer && <AnswerView answer={message.answer} />}
            {message.answer && message.document && <div className="h-4" />}
            {message.document && <DocumentCard doc={message.document} />}
          </>
        )}

        {message.kind === "clarify" && (
          <>
            <IntentChips intents={message.intents} />
            <ClarifyCard questions={message.questions} onPick={onPickQuestion} />
          </>
        )}

        {message.kind === "message" && (
          <p className="text-[15px] leading-relaxed">{message.text}</p>
        )}

        {message.kind === "error" && (
          <div className="flex items-center gap-2 text-sm text-red-500">
            <TriangleAlert size={16} /> {message.detail}
          </div>
        )}
      </div>
    </div>
  );
}
