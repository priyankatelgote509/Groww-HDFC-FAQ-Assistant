import { AssistantAvatar } from "./AssistantAvatar";

export function TypingIndicator() {
  return (
    <div className="flex animate-fade-up items-start gap-3" aria-live="polite">
      <AssistantAvatar />
      <div className="rounded-2xl rounded-tl-md border border-groww-line bg-white px-4 py-3.5 shadow-card">
        <span className="sr-only">Assistant is typing…</span>
        <span className="flex items-center gap-1.5" aria-hidden>
          <span
            className="h-2 w-2 animate-bounce-dot rounded-full bg-groww-green"
            style={{ animationDelay: "0ms" }}
          />
          <span
            className="h-2 w-2 animate-bounce-dot rounded-full bg-groww-green"
            style={{ animationDelay: "150ms" }}
          />
          <span
            className="h-2 w-2 animate-bounce-dot rounded-full bg-groww-green"
            style={{ animationDelay: "300ms" }}
          />
        </span>
      </div>
    </div>
  );
}
