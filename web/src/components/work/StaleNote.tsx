import { AlertTriangle } from "lucide-react";

/** An item's flags in the server's words: the date that passed and the next step. */
export function StaleNote({ text }: { text: string | null }) {
  if (!text) return null;
  return (
    <p className="flex items-start gap-1 text-xs text-warning-muted-foreground">
      <AlertTriangle className="mt-0.5 size-3 shrink-0" aria-hidden />
      {text}
    </p>
  );
}
