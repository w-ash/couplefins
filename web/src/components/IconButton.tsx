import { Loader2, type LucideIcon } from "lucide-react";
import type { ButtonHTMLAttributes } from "react";
import { cn } from "@/lib/cn";

type IconTone = "muted" | "destructive";

const tones: Record<IconTone, string> = {
  muted: "hover:bg-muted hover:text-foreground",
  destructive: "hover:bg-destructive/10 hover:text-destructive",
};

/** An icon-only button: its label names it, and it is a 44px target on phones. */
export function IconButton({
  label,
  icon: Icon,
  tone = "muted",
  pending = false,
  disabled,
  className,
  ...props
}: Omit<ButtonHTMLAttributes<HTMLButtonElement>, "children" | "type"> & {
  label: string;
  icon: LucideIcon;
  tone?: IconTone;
  /** Shows a spinner and disables the button while its action runs. */
  pending?: boolean;
}) {
  const Shown = pending ? Loader2 : Icon;
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      disabled={disabled || pending}
      className={cn(
        "inline-flex size-11 shrink-0 items-center justify-center rounded-md text-muted-foreground transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50 sm:size-8",
        tones[tone],
        className,
      )}
      {...props}
    >
      <Shown className={cn("size-4", pending && "animate-spin")} aria-hidden />
    </button>
  );
}
