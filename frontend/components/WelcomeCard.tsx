import type { WelcomeResponse } from "@/lib/types";
import { ArrowRightIcon, SparkIcon } from "./icons";
import { Disclaimer } from "./Disclaimer";

export function WelcomeCard({
  welcome,
  onPick,
}: {
  welcome: WelcomeResponse;
  onPick: (question: string) => void;
}) {
  return (
    <section className="animate-fade-up rounded-2xl border border-groww-line bg-white p-5 shadow-card sm:p-7">
      <div className="mb-4 inline-flex items-center gap-2 rounded-full bg-groww-green/10 px-3 py-1 text-xs font-semibold text-groww-teal">
        <SparkIcon className="h-3.5 w-3.5" />
        Ask about HDFC schemes
      </div>

      <h1 className="text-xl font-semibold tracking-tight text-groww-ink sm:text-2xl">
        {welcome.welcome}
      </h1>
      <p className="mt-2 text-sm text-groww-muted">
        Tap a question to get a cited, facts-only answer.
      </p>

      <div className="mt-5 grid gap-3">
        {welcome.examples.map((question) => (
          <button
            key={question}
            type="button"
            onClick={() => onPick(question)}
            className="group flex items-center justify-between gap-3 rounded-xl border border-groww-line bg-groww-mist/60 px-4 py-3 text-left text-sm font-medium text-groww-ink transition hover:border-groww-green/50 hover:bg-groww-green/5 focus:outline-none focus-visible:ring-2 focus-visible:ring-groww-green/60"
          >
            <span>{question}</span>
            <ArrowRightIcon className="h-4 w-4 shrink-0 text-groww-muted transition group-hover:translate-x-0.5 group-hover:text-groww-teal" />
          </button>
        ))}
      </div>

      <div className="mt-5 border-t border-groww-line pt-4">
        <Disclaimer text={welcome.disclaimer} />
      </div>
    </section>
  );
}
