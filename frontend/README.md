# Frontend — Groww HDFC Mutual Fund FAQ

Next.js (App Router) + React + Tailwind chat UI for the facts-only HDFC Mutual
Fund assistant.

## Run

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:3000. The backend must be running at
`http://localhost:8000` (see the root `README.md`).

To point at a different API host, copy `.env.local.example` to `.env.local` and
set `NEXT_PUBLIC_API_BASE_URL`.

## Structure

```
app/
  layout.tsx        # metadata + global styles
  page.tsx          # chat screen state (welcome, messages, input)
  globals.css       # Tailwind layers + scrollbar/motion tweaks
components/
  Header.tsx        # brand bar + "New chat"
  ChatWindow.tsx    # scroll area, welcome vs. message list
  WelcomeCard.tsx   # welcome line + 3 clickable examples
  MessageBubble.tsx # user + assistant bubbles (citation, date, type badge)
  InputBox.tsx      # bottom-anchored composer (Enter sends)
  CitationLink.tsx  # exactly one visible source link
  Disclaimer.tsx    # persistent "Facts-only" note
  TypingIndicator.tsx
  AssistantAvatar.tsx
  icons.tsx
lib/
  api.ts            # GET /welcome, POST /chat
  types.ts          # API contract types
  clipboard.ts      # copy with legacy fallback
```

## Behaviour

- On load: welcome line, three example questions, and the disclaimer.
- Clicking an example fills the composer and submits immediately.
- Answers render above; the composer stays anchored at the bottom.
- Fact answers show one source link plus `Last updated from sources: <date>`.
- Refusals/performance replies show a "Learn more" link instead of a source.
- Each answer has a **Copy** button (async Clipboard API with a legacy
  `execCommand` fallback) that copies the answer, source, date and disclaimer.
- Send is disabled while a request is in flight; a typing indicator is shown and
  new messages are announced to screen readers (`aria-live`).
- `Enter` sends, `Shift+Enter` inserts a newline.
- If the backend is unreachable, the welcome state still renders from local
  defaults and errors appear as a friendly bubble.
- Auto-scroll respects `prefers-reduced-motion` and returns to the top on reset.
