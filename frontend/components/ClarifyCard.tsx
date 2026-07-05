import { HelpCircle } from "lucide-react";

/** Shows the clarifying questions the orchestrator needs answered before it can
 * give a grounded answer. Clicking a question drops it into the composer. */
export default function ClarifyCard({
  questions,
  onPick,
}: {
  questions: string[];
  onPick?: (q: string) => void;
}) {
  return (
    <div className="rounded-xl border border-accent/30 bg-accent/5 p-4">
      <div className="mb-2 flex items-center gap-2 text-sm font-medium text-accent">
        <HelpCircle size={16} /> A few details so I can answer accurately
      </div>
      <ul className="space-y-1.5">
        {questions.map((q, i) => (
          <li key={i}>
            <button
              onClick={() => onPick?.(q)}
              className="text-left text-sm text-foreground/90 hover:text-accent"
            >
              {i + 1}. {q}
            </button>
          </li>
        ))}
      </ul>
      <p className="mt-3 text-xs text-muted">
        Reply with these details and I&apos;ll continue.
      </p>
    </div>
  );
}
