import type { FinalAnswer, DraftedDocument } from "./api";

// UI-side message model. Assistant messages carry a `kind` mirroring the
// backend result types so <ChatMessage> can render the right component.
export type UiMessage =
  | { id: string; role: "user"; text: string }
  | {
      id: string;
      role: "assistant";
      kind: "turn";
      intents: string[];
      summary: string | null;
      answer: FinalAnswer | null;
      document: DraftedDocument | null;
    }
  | { id: string; role: "assistant"; kind: "clarify"; intents: string[]; questions: string[]; rationale: string }
  | { id: string; role: "assistant"; kind: "message"; intents: string[]; text: string }
  | { id: string; role: "assistant"; kind: "error"; detail: string };

export function newId(): string {
  return Math.random().toString(36).slice(2) + Date.now().toString(36);
}
