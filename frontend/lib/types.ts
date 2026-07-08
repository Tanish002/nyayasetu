import type { Citation, DraftedDocument } from "./api";

// UI-side message model. The `answer` kind holds a streamed prose answer (text
// grows as deltas arrive), plus citations/grounded/disclaimer that land at the
// end, and an optional drafted document.
export type UiMessage =
  | { id: string; role: "user"; text: string }
  | {
      id: string;
      role: "assistant";
      kind: "answer";
      intents: string[];
      text: string;
      streaming: boolean;
      citations: Citation[];
      grounded: boolean | null;
      disclaimer: string;
      document: DraftedDocument | null;
    }
  | { id: string; role: "assistant"; kind: "clarify"; intents: string[]; questions: string[]; rationale: string }
  | { id: string; role: "assistant"; kind: "message"; intents: string[]; text: string }
  | { id: string; role: "assistant"; kind: "error"; detail: string };

export function newId(): string {
  return Math.random().toString(36).slice(2) + Date.now().toString(36);
}
