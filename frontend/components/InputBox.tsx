"use client";

import { useEffect, useRef } from "react";
import { SendIcon, SpinnerIcon } from "./icons";

export function InputBox({
  value,
  onChange,
  onSubmit,
  sending,
  maxLength = 1000,
}: {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  sending: boolean;
  maxLength?: number;
}) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const element = textareaRef.current;
    if (!element) {
      return;
    }
    element.style.height = "auto";
    element.style.height = `${Math.min(element.scrollHeight, 132)}px`;
  }, [value]);

  const canSend = value.trim().length > 0 && !sending;

  function submit() {
    if (canSend) {
      onSubmit();
    }
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
      className="flex items-end gap-2 rounded-2xl border border-groww-line bg-white p-2 shadow-card transition focus-within:border-groww-green/60 focus-within:ring-2 focus-within:ring-groww-green/20"
    >
      <label htmlFor="chat-input" className="sr-only">
        Ask a question about HDFC Mutual Fund schemes
      </label>
      <textarea
        id="chat-input"
        ref={textareaRef}
        rows={1}
        value={value}
        maxLength={maxLength}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            submit();
          }
        }}
        placeholder="Ask about expense ratio, exit load, lock-in…"
        className="max-h-[132px] min-h-[44px] flex-1 resize-none bg-transparent px-3 py-2.5 text-[15px] leading-relaxed text-groww-ink placeholder:text-groww-muted/70 focus:outline-none"
        aria-describedby="chat-input-hint"
      />
      <button
        type="submit"
        disabled={!canSend}
        aria-label="Send question"
        className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-groww-teal text-white transition hover:bg-groww-teal-dark disabled:cursor-not-allowed disabled:bg-groww-line disabled:text-groww-muted focus:outline-none focus-visible:ring-2 focus-visible:ring-groww-green/60"
      >
        {sending ? (
          <SpinnerIcon className="h-5 w-5 animate-spin" />
        ) : (
          <SendIcon className="h-5 w-5" />
        )}
      </button>
      <span id="chat-input-hint" className="sr-only">
        Press Enter to send, Shift+Enter for a new line. Maximum {maxLength}{" "}
        characters.
      </span>
    </form>
  );
}
