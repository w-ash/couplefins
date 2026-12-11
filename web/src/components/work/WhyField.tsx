import { useId } from "react";
import { cn } from "@/lib/cn";
import { baseInputClass, fieldLabelClass } from "@/lib/input-styles";

/** The why every tracker write records: required when `needed`, otherwise optional. */
export function WhyField({
  value,
  onChange,
  needed = false,
}: {
  value: string;
  onChange: (value: string) => void;
  needed?: boolean;
}) {
  const hintId = useId();
  return (
    <div className="space-y-1">
      <label className={fieldLabelClass}>
        Why ({needed ? "needed" : "optional"})
        <textarea
          value={value}
          onChange={(e) => onChange(e.target.value)}
          rows={2}
          required={needed}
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
