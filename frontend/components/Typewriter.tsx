"use client";

import { useEffect, useMemo, useState } from "react";
import Markdown from "./Markdown";

/**
 * Reveals `text` progressively for a chatbot typing effect. Because Groq streams
 * the whole answer in ~1s (a few big chunks), this paces the on-screen reveal so
 * it feels like natural typing rather than a sudden dump. Keeps revealing until it
 * has caught up to the full text after streaming ends.
 */
export default function Typewriter({
  text,
  streaming,
  step = 3,
  intervalMs = 24,
}: {
  text: string;
  streaming: boolean;
  step?: number;
  intervalMs?: number;
}) {
  const [count, setCount] = useState(0);
  const tokens = useMemo(() => text.split(/(\s+)/), [text]); // words + whitespace

  useEffect(() => {
    if (count >= tokens.length) return;
    const t = setTimeout(() => setCount((c) => Math.min(c + step, tokens.length)), intervalMs);
    return () => clearTimeout(t);
  }, [count, tokens.length, step, intervalMs]);

  const shown = tokens.slice(0, count).join("");
  const typing = streaming || count < tokens.length;

  return (
    <div>
      <Markdown>{shown}</Markdown>
      {typing && <span className="cursor-blink text-accent">▍</span>}
    </div>
  );
}
