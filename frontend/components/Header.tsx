import { LeafIcon } from "./icons";

export function Header({
  canReset = false,
  onReset,
}: {
  canReset?: boolean;
  onReset?: () => void;
}) {
  return (
    <header className="sticky top-0 z-20 shrink-0 border-b border-groww-line/80 bg-white/85 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-3xl items-center justify-between gap-2 px-3 sm:gap-3 sm:px-6">
        <div className="flex min-w-0 items-center gap-2.5 sm:gap-3">
          <div className="grid h-8 w-8 shrink-0 place-items-center rounded-xl bg-groww-teal text-white shadow-sm sm:h-9 sm:w-9">
            <LeafIcon className="h-4 w-4 sm:h-5 sm:w-5" />
          </div>
          <div className="min-w-0">
            <p className="truncate text-[13px] font-semibold leading-tight text-groww-ink sm:text-sm">
              HDFC Mutual Fund FAQ
            </p>
            <p className="hidden truncate text-xs text-groww-muted sm:block">
              Sourced from approved Groww pages
            </p>
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <span className="hidden rounded-full border border-groww-green/30 bg-groww-green/10 px-3 py-1 text-xs font-medium text-groww-teal sm:inline">
            Facts-only
          </span>
          {canReset ? (
            <button
              type="button"
              onClick={onReset}
              className="rounded-full border border-groww-line px-2.5 py-1.5 text-xs font-medium text-groww-muted transition hover:border-groww-teal/40 hover:text-groww-teal focus:outline-none focus-visible:ring-2 focus-visible:ring-groww-green/60 sm:px-3"
            >
              New chat
            </button>
          ) : null}
        </div>
      </div>
    </header>
  );
}
