import { useId } from "react";
import { cn } from "@/lib/cn";
import { baseInputClass, fieldLabelClass } from "@/lib/input-styles";

/** The why every tracker write records. `need` says why one is needed; without it, optional. */
export function WhyField({
  value,
  onChange,
  need,
}: {
  value: string;
  onChange: (value: string) => void;
  need?: string;
}) {
  const hintId = useId();
  return (
    <div className="space-y-1">
      <label className={fieldLabelClass}>
        {need ? `Why (${need})` : "Why (optional)"}
        <textarea
          value={value}
          onChange={(e) => onChange(e.target.value)}
          rows={2}
          required={need !== undefined}
          aria-describedby={hintId}
          className={cn("w-full", baseInputClass)}
        />
      </label>
      <p id={hintId} className="text-xs text-muted-foreground">
        Kept with the change in the item's history.
      </p>
    </div>
  );
}

/** The why to send: the one written, or a plain default when none is needed. */
export function whyOrDefault(why: string, fallback: string): string {
  return why.trim() || fallback;
}

/** The reason a date move asks for a why. */
export const DATE_MOVE = "needed for a date move";
