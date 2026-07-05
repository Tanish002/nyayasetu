import { ExternalLink, ScrollText } from "lucide-react";
import type { Citation } from "@/lib/api";

/** A clickable source card linking to the underlying bare-act provision. */
export default function CitationCard({ citation }: { citation: Citation }) {
  const inner = (
    <div className="flex items-start gap-2 rounded-lg border border-border bg-background px-3 py-2 transition-colors hover:border-accent">
      <ScrollText size={15} className="mt-0.5 shrink-0 text-accent" />
      <div className="min-w-0">
        <div className="flex items-center gap-1 text-sm font-medium">
          <span>{citation.section_ref}</span>
          {citation.source_url && <ExternalLink size={12} className="text-muted" />}
        </div>
        <div className="truncate text-xs text-muted">{citation.title}</div>
      </div>
    </div>
  );

  return citation.source_url ? (
    <a href={citation.source_url} target="_blank" rel="noopener noreferrer" className="block">
      {inner}
    </a>
  ) : (
    inner
  );
}
