import { LeafIcon } from "./icons";

export function AssistantAvatar() {
  return (
    <div
      className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-full bg-groww-teal text-white shadow-sm"
      aria-hidden
    >
      <LeafIcon className="h-4 w-4" />
    </div>
  );
}
