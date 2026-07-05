# Frontend — NyayaSetu

ChatGPT-style chat UI for the AI Legal Assistant. Next.js 16 (App Router),
React 19, TypeScript, Tailwind v4. See the [root README](../README.md) for the
project overview.

## Setup

```bash
npm install
echo "NEXT_PUBLIC_API_BASE=http://localhost:8000" > .env.local
npm run dev            # http://localhost:3000
```

The backend must be running (see [backend/README.md](../backend/README.md)).

## Features

- Streaming turns over SSE with live agent-status ("searching legal sources", …)
- **Citation cards** linking to the underlying bare-act provisions
- **Document viewer** with copy-to-clipboard for drafted documents
- **Clarifying-question** cards (click a question to answer it)
- Grounded / "not found in sources" badges (surfaces the citation-verification gate)
- Agent/intent chips showing which agents ran
- Markdown rendering, dark mode, conversation sidebar, responsive layout

## Layout

```
app/          App Router (layout, page, globals.css)
components/   Sidebar, ChatMessage, AnswerView, CitationCard, DocumentCard,
              ClarifyCard, AgentStatus, Composer, ThemeToggle, Markdown
lib/          typed API client + SSE stream parser (api.ts), UI types (types.ts)
```
