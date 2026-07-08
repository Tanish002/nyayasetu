import { Loader2 } from "lucide-react";

const LABELS: Record<string, string> = {
  analyzing: "Understanding your question",
  "searching legal sources": "Searching legal sources",
  "drafting your document": "Drafting your document",
  reconnecting: "Reconnecting to finish your answer",
};

/** Transient progress indicator shown while a turn streams. */
export default function AgentStatus({ stage }: { stage: string }) {
  return (
    <div className="flex items-center gap-2 text-sm text-muted">
      <Loader2 size={15} className="animate-spin text-accent" />
      <span>{LABELS[stage] ?? stage}</span>
      <span className="cursor-blink">…</span>
    </div>
  );
}
