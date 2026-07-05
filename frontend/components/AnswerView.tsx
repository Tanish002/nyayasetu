"use client";

import { useState } from "react";
import { AlertTriangle, BadgeCheck, Check, Copy, Info } from "lucide-react";
import type { FinalAnswer } from "@/lib/api";
import Markdown from "./Markdown";
import CitationCard from "./CitationCard";

/** Renders the 6-part grounded answer: direct answer, explanation, laws,
 * exceptions, citations, disclaimer — plus a grounded/ungrounded badge. */
export default function AnswerView({ answer }: { answer: FinalAnswer }) {
  const [copied, setCopied] = useState(false);

  function copyAll() {
    const laws = answer.relevant_laws.map((l) => `${l.statute} — ${l.section}`).join("\n");
    const cites = answer.citations.map((c) => `${c.section_ref} — ${c.title}`).join("\n");
    const text = [
      answer.direct_answer,
      "",
      answer.explanation,
      laws && `\nRelevant laws:\n${laws}`,
      cites && `\nCitations:\n${cites}`,
      `\n${answer.disclaimer}`,
    ]
      .filter(Boolean)
      .join("\n");
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  return (
    <div className="space-y-4">
      {/* Grounded badge + copy */}
      <div className="flex items-center justify-between">
        {answer.grounded ? (
          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/10 px-2 py-0.5 text-xs font-medium text-emerald-600 dark:text-emerald-400">
            <BadgeCheck size={13} /> Grounded in cited law
          </span>
        ) : (
          <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/10 px-2 py-0.5 text-xs font-medium text-amber-600 dark:text-amber-400">
            <AlertTriangle size={13} /> Not found in sources
          </span>
        )}
        <button
          onClick={copyAll}
          className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs text-muted hover:bg-background hover:text-foreground"
        >
          {copied ? <Check size={13} /> : <Copy size={13} />}
          {copied ? "Copied" : "Copy"}
        </button>
      </div>

      {/* Direct answer */}
      <p className="text-[15px] font-medium leading-relaxed">{answer.direct_answer}</p>

      {/* Explanation */}
      {answer.explanation && <Markdown>{answer.explanation}</Markdown>}

      {/* Relevant laws */}
      {answer.relevant_laws.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {answer.relevant_laws.map((law, i) => (
            <span
              key={i}
              className="rounded-md border border-border bg-background px-2 py-1 text-xs"
            >
              <span className="font-medium">{law.section}</span>
              <span className="text-muted"> · {law.statute}</span>
            </span>
          ))}
        </div>
      )}

      {/* Exceptions */}
      {answer.exceptions.length > 0 && (
        <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3">
          <div className="mb-1 flex items-center gap-1 text-xs font-semibold text-amber-600 dark:text-amber-400">
            <Info size={13} /> Exceptions &amp; conditions
          </div>
          <ul className="list-disc space-y-1 pl-4 text-sm">
            {answer.exceptions.map((e, i) => (
              <li key={i}>{e}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Citations */}
      {answer.citations.length > 0 && (
        <div>
          <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">
            Sources
          </div>
          <div className="grid gap-2 sm:grid-cols-2">
            {answer.citations.map((c, i) => (
              <CitationCard key={i} citation={c} />
            ))}
          </div>
        </div>
      )}

      {/* Disclaimer */}
      <p className="border-t border-border pt-3 text-xs italic text-muted">{answer.disclaimer}</p>
    </div>
  );
}
