"use client";

import { MessageSquare, Plus, Scale } from "lucide-react";
import type { ConversationSummary } from "@/lib/api";

export default function Sidebar({
  conversations,
  activeId,
  onNew,
  onSelect,
}: {
  conversations: ConversationSummary[];
  activeId: number | null;
  onNew: () => void;
  onSelect: (id: number) => void;
}) {
  return (
    <aside className="hidden w-64 shrink-0 flex-col border-r border-border bg-surface md:flex">
      <div className="flex items-center gap-2 px-4 py-4 text-sm font-semibold">
        <Scale size={18} className="text-accent" />
        NyayaSetu
      </div>

      <div className="px-3">
        <button
          onClick={onNew}
          className="flex w-full items-center gap-2 rounded-lg border border-border px-3 py-2 text-sm hover:border-accent hover:text-accent"
        >
          <Plus size={16} /> New chat
        </button>
      </div>

      <nav className="mt-3 flex-1 overflow-y-auto px-2 pb-4">
        {conversations.map((c) => (
          <button
            key={c.id}
            onClick={() => onSelect(c.id)}
            className={`flex w-full items-center gap-2 truncate rounded-lg px-2 py-2 text-left text-sm transition-colors ${
              c.id === activeId ? "bg-accent/10 text-accent" : "text-muted hover:bg-background"
            }`}
          >
            <MessageSquare size={14} className="shrink-0" />
            <span className="truncate">{c.title}</span>
          </button>
        ))}
      </nav>
    </aside>
  );
}
