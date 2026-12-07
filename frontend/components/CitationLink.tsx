import type { Citation } from "@/lib/types";
import { ExternalLinkIcon, LinkIcon } from "./icons";

export function CitationLink({
  citation,
  label = "Source",
}: {
  citation: Citation;
  label?: string;
}) {
  return (
    <a
      href={citation.url}
      target="_blank"
      rel="noopener noreferrer"
      title={citation.title}
      className="group inline-flex max-w-full items-center gap-1.5 rounded text-sm font-medium text-groww-teal underline-offset-4 hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-groww-green/60"
    >
      <LinkIcon className="h-4 w-4 shrink-0" />
      <span className="truncate">
        {label}: {citation.title}
      </span>
      <ExternalLinkIcon className="h-3.5 w-3.5 shrink-0 opacity-60 transition group-hover:opacity-100" />
    </a>
  );
}
