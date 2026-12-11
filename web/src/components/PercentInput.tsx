import { InlineError } from "@/components/InlineError";
import { cn } from "@/lib/cn";
import { inputErrorClass, percentInputClass } from "@/lib/input-styles";

/** A 0–100 number input with its "%" sign; an error says the allowed range. */
export function PercentInput({
  id,
  value,
  onChange,
  disabled,
  error,
  placeholder,
}: {
  id?: string;
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
  error?: boolean;
  placeholder?: string;
}) {
  return (
    <>
      <input
        id={id}
        type="number"
        inputMode="decimal"
        min={0}
        max={100}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className={cn(percentInputClass, error && inputErrorClass)}
        disabled={disabled}
        aria-invalid={error || undefined}
      />
      <span>%</span>
      {error && <InlineError>0–100</InlineError>}
    </>
  );
}
