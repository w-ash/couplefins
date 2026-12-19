import { Loader2, type LucideIcon } from "lucide-react";
import type {
  AnchorHTMLAttributes,
  ButtonHTMLAttributes,
  ReactNode,
} from "react";
import { Link } from "react-router";
import { Tooltip } from "@/components/Tooltip";
import { cn } from "@/lib/cn";

type IconTone = "muted" | "destructive" | "inverted";

const tones: Record<IconTone, string> = {
  muted:
    "text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:ring-ring",
  destructive:
    "text-muted-foreground hover:bg-destructive/10 hover:text-destructive focus-visible:ring-ring",
  /** On the inverted surface of a toast. */
  inverted:
    "text-background/80 hover:bg-background/15 hover:text-background focus-visible:ring-background",
};

/**
 * An icon-only button: its label names it, its tooltip (the label, unless given) shows
 * on hover and keyboard focus, and it is a 44px target on phones. With `to` it is a
 * link with the same look.
 */
export function IconButton({
  label,
  tooltip,
  icon: Icon,
  tone = "muted",
  pending = false,
  to,
  disabled,
  className,
  ...props
}: Omit<ButtonHTMLAttributes<HTMLButtonElement>, "children" | "type"> & {
  label: string;
  /** Words about the button; the default is its label. */
  tooltip?: ReactNode;
  icon: LucideIcon;
  tone?: IconTone;
  /** Shows a spinner and disables the button while its action runs. */
  pending?: boolean;
  /** Makes it a link to this path; a disabled or pending one stays a disabled button. */
  to?: string;
}) {
  const Shown = pending ? Loader2 : Icon;
  const look = cn(
    "inline-flex size-11 shrink-0 items-center justify-center rounded-lg transition-colors focus-visible:outline-none focus-visible:ring-2 disabled:opacity-50 sm:size-8",
    tones[tone],
    className,
  );
  const icon = (
    <Shown className={cn("size-4", pending && "animate-spin")} aria-hidden />
  );
  return (
    <Tooltip content={tooltip ?? label} names={tooltip === undefined}>
      {to === undefined || disabled || pending ? (
        <button
          type="button"
          aria-label={label}
          disabled={disabled || pending}
          className={look}
          {...props}
        >
          {icon}
        </button>
      ) : (
        <Link
          to={to}
          aria-label={label}
          className={look}
          {...(props as AnchorHTMLAttributes<HTMLAnchorElement>)}
        >
          {icon}
        </Link>
      )}
    </Tooltip>
  );
}
