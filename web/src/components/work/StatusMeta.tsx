import { AlertTriangle } from "lucide-react";
import { staleText, statusText } from "@/lib/work";

/** Who set the status, from what, and when; a stale status says so in words. */
export function StatusMeta({
  status,
  flags,
}: {
  status: {
    status_by: string | null;
    status_source: string | null;
    status_at: string | null;
  };
  flags: readonly string[];
}) {
  const meta = statusText(status);
  const stale = staleText(flags);
  if (!meta && !stale) return null;
  return (
    <div className="space-y-0.5 text-xs text-muted-foreground">
      {meta && <p>{meta}</p>}
      {stale && (
        <p className="flex items-center gap-1 text-warning-muted-foreground">
          <AlertTriangle className="size-3 shrink-0" aria-hidden />
          {stale}
        </p>
      )}
    </div>
  );
}
