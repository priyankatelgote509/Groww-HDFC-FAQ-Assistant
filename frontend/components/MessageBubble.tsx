"use client";

import { useState } from "react";
import type { ChatResponse, ResponseType } from "@/lib/types";
import { writeClipboard } from "@/lib/clipboard";
import { AssistantAvatar } from "./AssistantAvatar";
import { CitationLink } from "./CitationLink";
import { CheckIcon, CopyIcon } from "./icons";

const BADGES: Partial<Record<ResponseType, { label: string; className: string }>> = {
  fact: {
    label: "From approved sources",
    className: "border-groww-green/25 bg-groww-green/10 text-groww-teal",
  },
  refusal: {
    label: "No advice",
    className: "border-amber-200 bg-amber-50 text-amber-700",
  },
  performance: {
    label: "No return claims",
    className: "border-amber-200 bg-amber-50 text-amber-700",
  },
  pii_block: {
    label: "Privacy protected",
    className: "border-rose-200 bg-rose-50 text-rose-700",
  },
  out_of_scope: {
    label: "Not in approved sources",
    className: "border-slate-200 bg-slate-100 text-slate-600",
  },
  error: {
    label: "Something went wrong",
    className: "border-rose-200 bg-rose-50 text-rose-700",
  },
};

function copyableText(response: ChatResponse): string {
  const lines = [response.answer];
  if (response.citation) {
    lines.push(`Source: ${response.citation.title} (${response.citation.url})`);
  }
  if (response.last_updated_from_sources) {
    lines.push(`Last updated from sources: ${response.last_updated_from_sources}`);
  }
  lines.push(response.disclaimer);
  return lines.join("\n");
}

export function UserBubble({ text }: { text: string }) {
  return (
    <div className="flex animate-fade-up justify-end">
      <div className="max-w-[85%] rounded-2xl rounded-br-md bg-groww-teal px-4 py-3 text-[15px] leading-relaxed text-white shadow-sm sm:max-w-[75%]">
        {text}
      </div>
    </div>
  );
}

export function MessageBubble({
  response,
  error,
}: {
  response?: ChatResponse;
  error?: string;
}) {
  const [copied, setCopied] = useState(false);

  if (error) {
    return (
      <div className="flex animate-fade-up items-start gap-3">
        <AssistantAvatar />
        <div className="max-w-[88%] rounded-2xl rounded-tl-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm leading-relaxed text-rose-700 shadow-card sm:max-w-[80%]">
          {error}
        </div>
      </div>
    );
  }

  if (!response) {
    return null;
  }

  const badge = BADGES[response.type];
  const isFact = response.type === "fact";

  async function copyAnswer() {
    if (!response) {
      return;
    }
    const text = copyableText(response);
    if (await writeClipboard(text)) {
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    }
  }

  return (
    <div className="flex animate-fade-up items-start gap-3">
      <AssistantAvatar />
      <div className="min-w-0 max-w-[88%] rounded-2xl rounded-tl-md border border-groww-line bg-white p-4 shadow-card sm:max-w-[80%] sm:p-5">
        {badge ? (
          <span
            className={`mb-2 inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${badge.className}`}
          >
            {badge.label}
          </span>
        ) : null}

        <p className="whitespace-pre-line text-[15px] leading-relaxed text-groww-ink">
          {response.answer}
        </p>

        {response.citation ? (
          <div className="mt-3 border-t border-groww-line/70 pt-3">
            <CitationLink
              citation={response.citation}
              label={isFact ? "Source" : "Learn more"}
            />
          </div>
        ) : null}

        <div className="mt-2 flex items-center justify-between gap-2">
          {response.last_updated_from_sources ? (
            <p className="text-xs text-groww-muted">
              Last updated from sources:{" "}
              <span className="font-medium text-groww-ink/80">
                {response.last_updated_from_sources}
              </span>
            </p>
          ) : (
            <span />
          )}
          <button
            type="button"
            onClick={copyAnswer}
            aria-label={copied ? "Answer copied" : "Copy answer"}
            className="inline-flex shrink-0 items-center gap-1 rounded-md px-1.5 py-1 text-[11px] font-medium text-groww-muted transition hover:bg-groww-mist hover:text-groww-teal focus:outline-none focus-visible:ring-2 focus-visible:ring-groww-green/60"
          >
            {copied ? (
              <CheckIcon className="h-3.5 w-3.5" />
            ) : (
              <CopyIcon className="h-3.5 w-3.5" />
            )}
            <span>{copied ? "Copied" : "Copy"}</span>
          </button>
        </div>
      </div>
    </div>
  );
}
