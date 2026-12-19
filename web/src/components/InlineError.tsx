import { AlertTriangle } from "lucide-react";
import { Button } from "@/components/Button";
import { W } from "@/lib/home-words";

/** A failure in place, in a line; with `onRetry`, a quiet "Try again" after it. */
export function InlineError({
  children,
  onRetry,
}: {
  children: React.ReactNode;
  onRetry?: () => void;
}) {
  return (
    <span
      className="flex items-center gap-1.5 text-sm text-negative"
      role="alert"
    >
      <AlertTriangle className="size-3.5" />
      {children}
      {onRetry && (
        <Button variant="quiet" tone="primary" onClick={onRetry}>
          {W["state.retry"]}
        </Button>
      )}
    </span>
  );
}
