"use client";

import { useState } from "react";
import { Check, Copy, FileText } from "lucide-react";
import type { DraftedDocument } from "@/lib/api";
import Markdown from "./Markdown";

/** Renders a generated legal document with a copy-to-clipboard action. */
export default function DocumentCard({ doc }: { doc: DraftedDocument }) {
  const [copied, setCopied] = useState(false);

  function copy() {
    navigator.clipboard.writeText(doc.body);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  return (
    <div className="overflow-hidden rounded-xl border border-border">
      <div className="flex items-center justify-between border-b border-border bg-background px-4 py-2">
        <div className="flex items-center gap-2 text-sm font-medium">
          <FileText size={15} className="text-accent" />
          {doc.title}
        </div>
        <button
          onClick={copy}
          className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs text-muted hover:text-foreground"
        >
          {copied ? <Check size={13} /> : <Copy size={13} />}
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <div className="bg-surface px-4 py-3">
        <Markdown>{doc.body}</Markdown>
      </div>
      {doc.disclaimer && (
        <p className="border-t border-border px-4 py-2 text-xs italic text-muted">
          {doc.disclaimer}
        </p>
      )}
    </div>
  );
}
