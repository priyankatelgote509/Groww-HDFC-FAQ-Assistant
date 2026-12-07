"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ChatWindow } from "@/components/ChatWindow";
import { Disclaimer } from "@/components/Disclaimer";
import { Header } from "@/components/Header";
import { InputBox } from "@/components/InputBox";
import { askQuestion, getWelcome } from "@/lib/api";
import type { ChatMessage, WelcomeResponse } from "@/lib/types";

const FALLBACK_WELCOME: WelcomeResponse = {
  welcome: "Ask facts-only questions about HDFC Mutual Fund schemes on Groww.",
  examples: [
    "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
    "What is the lock-in period for HDFC ELSS Tax Saver Fund?",
    "How do I download my capital-gains statement?",
  ],
  disclaimer: "Facts-only. No investment advice.",
};

const ERROR_MESSAGE =
  "I couldn't reach the assistant just now. Please check that the backend is running and try again.";

function newId(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export default function Home() {
  const [welcome, setWelcome] = useState<WelcomeResponse>(FALLBACK_WELCOME);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const requestIdRef = useRef(0);

  useEffect(() => {
    let active = true;

    getWelcome()
      .then((data) => {
        if (active) {
          setWelcome(data);
        }
      })
      .catch(() => {
        // Keep the local fallback when the backend is unavailable.
      });

    return () => {
      active = false;
    };
  }, []);

  const send = useCallback(
    async (raw: string) => {
      const question = raw.trim();
      if (!question || isLoading) {
        return;
      }

      const requestId = requestIdRef.current + 1;
      requestIdRef.current = requestId;

      setInput("");
      setMessages((previous) => [
        ...previous,
        { id: newId(), role: "user", text: question },
      ]);
      setIsLoading(true);

      try {
        const response = await askQuestion(question);
        if (requestId !== requestIdRef.current) {
          return;
        }
        setMessages((previous) => [
          ...previous,
          { id: newId(), role: "assistant", response },
        ]);
      } catch {
        if (requestId !== requestIdRef.current) {
          return;
        }
        setMessages((previous) => [
          ...previous,
          { id: newId(), role: "assistant", error: ERROR_MESSAGE },
        ]);
      } finally {
        if (requestId === requestIdRef.current) {
          setIsLoading(false);
        }
      }
    },
    [isLoading],
  );

  const reset = useCallback(() => {
    requestIdRef.current += 1;
    setMessages([]);
    setInput("");
    setIsLoading(false);
  }, []);

  return (
    <div className="flex h-dvh flex-col bg-groww-mist">
      <Header canReset={messages.length > 0} onReset={reset} />

      <ChatWindow
        messages={messages}
        isLoading={isLoading}
        welcome={welcome}
        onPickExample={(question) => {
          setInput(question);
          void send(question);
        }}
      />

      <footer className="shrink-0 border-t border-groww-line bg-white/90 backdrop-blur">
        <div className="mx-auto w-full max-w-3xl px-4 pb-3 pt-3 sm:px-6 sm:pb-4">
          <InputBox
            value={input}
            onChange={setInput}
            onSubmit={() => void send(input)}
            sending={isLoading}
          />
          <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
            <Disclaimer text={welcome.disclaimer} compact />
            <p className="hidden text-[11px] text-groww-muted sm:block">
              Answers cite one approved source · Last updated shown
            </p>
          </div>
        </div>
      </footer>
    </div>
  );
}
