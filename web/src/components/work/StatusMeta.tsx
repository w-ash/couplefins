import { AlertTriangle } from "lucide-react";
import { staleText, statusText } from "@/lib/work";

/** The warning that a status may be out of date, or nothing when no flag says so. */
export function StaleNote({ flags }: { flags: readonly string[] }) {
  const stale = staleText(flags);
  if (!stale) return null;
  return (
    <p className="flex items-center gap-1 text-xs text-warning-muted-foreground">
      <AlertTriangle className="size-3 shrink-0" aria-hidden />
      {stale}
    </p>
  );
}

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
  if (!meta && !staleText(flags)) return null;
  return (
    <div className="space-y-0.5 text-xs text-muted-foreground">
      {meta && <p>{meta}</p>}
      <StaleNote flags={flags} />
    </div>
  );
}
