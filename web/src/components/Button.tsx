import { Loader2 } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/cn";

type Variant = "primary" | "secondary" | "destructive" | "quiet";
type Size = "default" | "sm" | "compact" | "icon";
type QuietTone = "muted" | "primary" | "destructive" | "inverted";

const base =
  "inline-flex items-center justify-center font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background active:enabled:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50";

const variants: Record<Exclude<Variant, "quiet">, string> = {
  primary: "bg-primary text-primary-foreground hover:bg-primary-hover",
  secondary:
    "border border-input bg-card text-secondary-foreground hover:bg-muted",
  destructive:
    "bg-destructive text-primary-foreground hover:bg-destructive-hover",
};

/** Compact is 32 px tall from `md` up, for dense pages; below `md` it keeps the 44 px target. */
const sizes: Record<Size, string> = {
  default: "min-h-11 gap-2 rounded-lg px-4 py-2.5 shadow-sm",
  sm: "min-h-11 gap-2 rounded-lg px-3 py-2 text-sm shadow-sm",
  compact:
    "min-h-11 gap-1.5 rounded-lg px-3 text-sm shadow-sm md:h-8 md:min-h-0",
  icon: "size-9 gap-2 rounded-full",
};

/** A quiet button is text only: it takes no size, and its tone sets the text color. */
const quietTones: Record<QuietTone, string> = {
  muted: "text-muted-foreground hover:text-foreground",
  primary: "text-primary hover:text-primary-hover",
  destructive: "text-destructive hover:text-destructive-hover",
  /** On the inverted surface of a toast. */
  inverted: "text-primary-muted hover:text-background",
};

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  /** The text color of a quiet button. */
  tone?: QuietTone;
  loading?: boolean;
  loadingText?: string;
  icon?: ReactNode;
  fullWidth?: boolean;
}

/** A button's look, for a control that must be another element, as a popover's trigger. */
export function buttonClass({
  variant = "primary",
  size = "default",
  tone = "muted",
}: {
  variant?: Variant;
  size?: Size;
  tone?: QuietTone;
} = {}): string {
  return cn(
    base,
    variant === "quiet"
      ? cn(
          "min-h-11 gap-2 rounded-md py-1 text-sm sm:min-h-0",
          quietTones[tone],
        )
      : cn(variants[variant], sizes[size]),
  );
}

export function Button({
  variant = "primary",
  size = "default",
  tone = "muted",
  loading = false,
  loadingText,
  icon,
  type = "button",
  fullWidth = false,
  disabled,
  children,
  className,
  ...props
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      className={cn(
        buttonClass({ variant, size, tone }),
        fullWidth && "w-full",
        className,
      )}
      {...props}
    >
      {loading ? (
        <>
          <Loader2 className="size-4 animate-spin" />
          {loadingText ?? children}
        </>
      ) : (
        <>
          {icon}
          {children}
        </>
      )}
    </button>
  );
}
