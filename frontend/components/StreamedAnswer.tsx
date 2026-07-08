"use client";

import { useState } from "react";
import { AlertTriangle, BadgeCheck, Check, Copy } from "lucide-react";
import type { Citation, DraftedDocument } from "@/lib/api";
import Typewriter from "./Typewriter";
import CitationCard from "./CitationCard";
import DocumentCard from "./DocumentCard";

export default function StreamedAnswer({
  text,
  streaming,
  citations,
  grounded,
  disclaimer,
  document,
}: {
  text: string;
  streaming: boolean;
  citations: Citation[];
  grounded: boolean | null;
  disclaimer: string;
  document: DraftedDocument | null;
}) {
  const [copied, setCopied] = useState(false);
  // Metadata (citations, badge, disclaimer) appears once streaming has finished.
  const showMeta = !streaming;

  function copy() {
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  return (
    <div className="space-y-4">
      {showMeta && (grounded !== null || text) && (
        <div className="flex items-center justify-between">
          {grounded === false ? (
            <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/10 px-2 py-0.5 text-xs font-medium text-amber-600 dark:text-amber-400">
              <AlertTriangle size={13} /> Not found in sources
            </span>
          ) : grounded ? (
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/10 px-2 py-0.5 text-xs font-medium text-emerald-600 dark:text-emerald-400">
              <BadgeCheck size={13} /> Grounded in cited law
            </span>
          ) : (
            <span />
          )}
          {text && (
            <button
              onClick={copy}
              className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs text-muted hover:bg-background hover:text-foreground"
            >
              {copied ? <Check size={13} /> : <Copy size={13} />}
              {copied ? "Copied" : "Copy"}
            </button>
          )}
        </div>
      )}

      {text && <Typewriter text={text} streaming={streaming} />}

      {showMeta && citations.length > 0 && (
        <div>
          <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Sources</div>
          <div className="grid gap-2 sm:grid-cols-2">
            {citations.map((c, i) => (
              <CitationCard key={i} citation={c} />
            ))}
          </div>
        </div>
      )}

      {document && <DocumentCard doc={document} />}

      {showMeta && disclaimer && (
        <p className="border-t border-border pt-3 text-xs italic text-muted">{disclaimer}</p>
      )}
    </div>
  );
}
