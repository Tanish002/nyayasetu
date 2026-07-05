"use client";

import { useEffect, useRef } from "react";
import { ArrowUp, Square } from "lucide-react";

export default function Composer({
  value,
  onChange,
  onSend,
  onStop,
  busy,
}: {
  value: string;
  onChange: (v: string) => void;
  onSend: () => void;
  onStop: () => void;
  busy: boolean;
}) {
  const ref = useRef<HTMLTextAreaElement>(null);

  // Auto-grow the textarea up to a max height.
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, 200) + "px";
  }, [value]);

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (!busy && value.trim()) onSend();
    }
  }

  return (
    <div className="mx-auto w-full max-w-3xl px-4 pb-4">
      <div className="flex items-end gap-2 rounded-2xl border border-border bg-surface p-2 shadow-sm focus-within:border-accent">
        <textarea
          ref={ref}
          rows={1}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder="Ask about your rights, a law, a procedure, or request a document…"
          className="max-h-[200px] flex-1 resize-none bg-transparent px-2 py-1.5 text-[15px] outline-none placeholder:text-muted"
        />
        {busy ? (
          <button
            onClick={onStop}
            aria-label="Stop"
            className="flex size-9 items-center justify-center rounded-xl bg-background text-foreground hover:bg-border"
          >
            <Square size={16} />
          </button>
        ) : (
          <button
            onClick={onSend}
            disabled={!value.trim()}
            aria-label="Send"
            className="flex size-9 items-center justify-center rounded-xl bg-accent text-white transition-opacity disabled:opacity-40"
          >
            <ArrowUp size={18} />
          </button>
        )}
      </div>
      <p className="mt-2 text-center text-[11px] text-muted">
        Educational legal information, not legal advice. Always verify with a qualified advocate.
      </p>
    </div>
  );
}
