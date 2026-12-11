import { Loader2 } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { errorMessage } from "@/api/client";
import type { MonthReference } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { formatMonthYear } from "@/lib/format";
import { textLinkClass } from "@/lib/input-styles";

export function Spinner() {
  return (
    <Loader2
      aria-hidden
      className="size-5 animate-spin text-muted-foreground"
    />
  );
}

export function PageLoading({ label }: { label: string }) {
  return (
    <div className="flex items-center justify-center gap-3 py-12 text-muted-foreground">
      <Spinner />
      <span className="text-sm">{label}</span>
    </div>
  );
}

/** A one-line loading state for a list inside a card. */
export function InlineLoading({ label }: { label: string }) {
  return (
    <p className="flex items-center gap-2 py-2 text-sm text-muted-foreground">
      <Loader2 aria-hidden className="size-4 animate-spin" />
      {label}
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
        {errorMessage(error, fallback)}
      </p>
      <Button variant="secondary" size="sm" onClick={onRetry} className="mt-3">
        Try Again
      </Button>
    </div>
  );
}

export function PageEmpty({
  icon,
  heading,
  description,
  action,
}: {
  icon: ReactNode;
  heading: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center py-16 text-center">
      <div className="text-muted-foreground [&>svg]:size-10">{icon}</div>
      <h2 className="mt-4 text-lg font-medium text-foreground">{heading}</h2>
      <p className="mt-1 text-sm text-muted-foreground">{description}</p>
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
