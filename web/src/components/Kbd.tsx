import { createContext, type ReactNode, useContext } from "react";
import { cn } from "@/lib/cn";

/** The keys are named as a Mac's. */
export const IS_MAC = /Mac|iPhone|iPad/.test(navigator.userAgent);

/** True inside an inverted layer (a tooltip), where a key takes a tint of that layer. */
export const InvertedSurface = createContext(false);

/**
 * A key or shortcut as the keyboard shows it, as in a hint, a tooltip or a menu.
 * `inline` fits it in a line of running text without pushing the line apart.
 */
export function Kbd({
  children,
  inline = false,
}: {
  children: ReactNode;
  inline?: boolean;
}) {
  const inverted = useContext(InvertedSurface);
  return (
    <kbd
      className={cn(
        "inline-flex min-w-5 items-center justify-center rounded-md border px-1.5 font-sans text-xs font-medium",
        inverted
          ? "border-background/25 bg-background/15 text-background"
          : "border-border bg-muted text-foreground",
        inline ? "py-0 align-top leading-[18px]" : "py-0.5",
      )}
    >
      {children}
    </kbd>
  );
}
