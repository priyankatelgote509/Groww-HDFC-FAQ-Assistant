"use client";

import { useEffect, useRef } from "react";
import type { ChatMessage, WelcomeResponse } from "@/lib/types";
import { MessageBubble, UserBubble } from "./MessageBubble";
import { TypingIndicator } from "./TypingIndicator";
import { WelcomeCard } from "./WelcomeCard";

export function ChatWindow({
  messages,
  isLoading,
  welcome,
  onPickExample,
}: {
  messages: ChatMessage[];
  isLoading: boolean;
  welcome: WelcomeResponse;
  onPickExample: (question: string) => void;
}) {
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const element = scrollRef.current;
    if (!element) {
      return;
    }
    const reduceMotion =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const showWelcome = messages.length === 0 && !isLoading;
    element.scrollTo({
      top: showWelcome ? 0 : element.scrollHeight,
      behavior: reduceMotion ? "auto" : "smooth",
    });
  }, [messages.length, isLoading]);

  return (
    <main
      ref={scrollRef}
      className="chat-scroll min-h-0 flex-1 overflow-y-auto"
      aria-label="Conversation"
    >
      <div className="mx-auto w-full max-w-3xl px-4 py-6 sm:px-6">
        {messages.length === 0 && !isLoading ? (
          <WelcomeCard welcome={welcome} onPick={onPickExample} />
        ) : (
          <div
            className="space-y-4"
            aria-live="polite"
            aria-relevant="additions text"
          >
            {messages.map((message) =>
              message.role === "user" ? (
                <UserBubble key={message.id} text={message.text ?? ""} />
              ) : (
                <MessageBubble
                  key={message.id}
                  response={message.response}
                  error={message.error}
                />
              ),
            )}
            {isLoading ? <TypingIndicator /> : null}
          </div>
        )}
      </div>
    </main>
  );
}
