import { Loader2 } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { errorText } from "@/api/client";
import type { MonthReference } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { InlineError } from "@/components/InlineError";
import { cn } from "@/lib/cn";
import { formatMonthYear } from "@/lib/format";
import { W } from "@/lib/home-words";
import { textLinkClass } from "@/lib/input-styles";

export function Spinner() {
  return (
    <Loader2
      aria-hidden
      className="size-5 animate-spin text-muted-foreground"
    />
  );
}

/** The label is visible, or with `quiet` only the spinner's accessible name. */
export function PageLoading({
  label,
  quiet = false,
}: {
  label: string;
  quiet?: boolean;
}) {
  return (
    <div
      role={quiet ? "status" : undefined}
      className="flex items-center justify-center gap-3 py-12 text-muted-foreground"
    >
      <Spinner />
      <span className={quiet ? "sr-only" : "text-sm"}>{label}</span>
    </div>
  );
}

/** A one-line loading state for a list inside a card; `quiet` as in `PageLoading`. */
export function InlineLoading({
  label,
  quiet = false,
}: {
  label: string;
  quiet?: boolean;
}) {
  return (
    <p
      role={quiet ? "status" : undefined}
      className="flex items-center gap-2 py-2 text-sm text-muted-foreground"
    >
      <Loader2 aria-hidden className="size-4 animate-spin" />
      <span className={cn(quiet && "sr-only")}>{label}</span>
    </p>
  );
}

export function PageError({
  error,
  onRetry,
  fallback = "An unexpected error occurred",
}: {
  error: unknown;
  onRetry: () => void;
  /** The words shown when the error carries no message of its own. */
  fallback?: string;
}) {
  return (
    <div
      role="alert"
      className="rounded-lg border border-destructive-border bg-destructive-muted p-4"
    >
      <p className="text-sm text-destructive-muted-foreground">
        {errorText(error, fallback)}
      </p>
      <Button variant="secondary" size="sm" onClick={onRetry} className="mt-3">
        {W["state.retry"]}
      </Button>
    </div>
  );
}

/**
 * In place of a Home read not there yet: a quiet spinner, or the failure in the server's
 * words with Try again; `inline`, in a line.
 */
export function NotLoaded({
  error,
  onRetry,
  inline = false,
}: {
  error?: unknown;
  onRetry?: () => void;
  inline?: boolean;
}) {
  if (!error) {
    const Loading = inline ? InlineLoading : PageLoading;
    return <Loading quiet label={W["state.loading_name"]} />;
  }
  return inline ? (
    <InlineError onRetry={onRetry}>
      {errorText(error, W["state.error"])}
    </InlineError>
  ) : (
    <PageError
      error={error}
      onRetry={() => onRetry?.()}
      fallback={W["state.error"]}
    />
  );
}

const emptySizes = {
  default: { box: "py-16", icon: "[&>svg]:size-10", heading: "text-lg" },
  compact: { box: "py-8", icon: "[&>svg]:size-8", heading: "text-base" },
} as const;

/** What is missing and what to do. `compact` sits inside a table or a panel. */
export function PageEmpty({
  icon,
  heading,
  description,
  action,
  size = "default",
}: {
  icon: ReactNode;
  heading: string;
  description?: string;
  action?: ReactNode;
  size?: keyof typeof emptySizes;
}) {
  const look = emptySizes[size];
  return (
    <div className={cn("flex flex-col items-center text-center", look.box)}>
      <div className={cn("text-muted-foreground", look.icon)}>{icon}</div>
      <h2 className={cn("mt-4 font-medium text-foreground", look.heading)}>
        {heading}
      </h2>
      {description && (
        <p className="mt-1 text-sm text-muted-foreground">{description}</p>
      )}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

/**
 * The actions under an empty state: "Upload CSV", and "or View [Month Year]"
 * when `view` names a latest month other than the one shown.
 */
export function EmptyStateActions({
  view,
}: {
  view?: {
    latestMonth: MonthReference | null;
    currentYear: number;
    currentMonth: number;
    path: string;
  };
}) {
  const other =
    view?.latestMonth &&
    (view.latestMonth.year !== view.currentYear ||
      view.latestMonth.month !== view.currentMonth)
      ? view.latestMonth
      : null;

  return (
    <div className="flex items-center gap-3 text-sm">
      <Link to="/upload" className={textLinkClass}>
        Upload CSV
      </Link>
      {other && view && (
        <>
          <span className="text-muted-foreground">or</span>
          <Link
            to={`/${view.path}?year=${other.year}&month=${other.month}`}
            className={textLinkClass}
          >
            View {formatMonthYear(other.year, other.month, "long")}
          </Link>
        </>
      )}
    </div>
  );
}
