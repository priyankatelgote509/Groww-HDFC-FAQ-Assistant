import { ShieldIcon } from "./icons";

export function Disclaimer({
  text = "Facts-only. No investment advice.",
  compact = false,
}: {
  text?: string;
  compact?: boolean;
}) {
  return (
    <p
      className={`inline-flex items-center gap-1.5 text-groww-muted ${
        compact ? "text-[11px]" : "text-xs"
      }`}
      role="note"
    >
      <ShieldIcon className={compact ? "h-3.5 w-3.5" : "h-4 w-4"} />
      <span>{text}</span>
    </p>
  );
}
