import { ChevronDown } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

/** A chevron pointing right while folded and down while open. */
export function ExpandChevron({ expanded }: { expanded: boolean }) {
  return (
    <ChevronDown
      aria-hidden
      className={cn(
        "size-4 shrink-0 text-muted-foreground transition-transform duration-150 motion-reduce:transition-none",
        !expanded && "-rotate-90",
      )}
    />
  );
}

/** A quiet button that shows or hides the content after it. */
export function DisclosureButton({
  expanded,
  onToggle,
  controls,
  size = "sm",
  className,
  children,
}: {
  expanded: boolean;
  onToggle: () => void;
  /** The id of the content it shows or hides, when that content stays mounted. */
  controls?: string;
  /** "xs" beside caption text. */
  size?: "sm" | "xs";
  className?: string;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      aria-expanded={expanded}
      aria-controls={controls}
      onClick={onToggle}
      className={cn(
        "flex min-h-11 items-center gap-1.5 rounded-md py-1 text-muted-foreground sm:min-h-0 transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
        size === "sm" ? "text-sm" : "text-xs",
        className,
      )}
    >
      <ExpandChevron expanded={expanded} />
      {children}
    </button>
  );
}
