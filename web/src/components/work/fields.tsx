import type { ReactNode } from "react";
import { Button } from "@/components/Button";
import { InlineError } from "@/components/InlineError";
import { DialogActions } from "@/components/ResponsiveDialog";
import { cn } from "@/lib/cn";
import {
  baseInputClass,
  fieldLabelClass,
  selectInputClass,
} from "@/lib/input-styles";
import { refusalText } from "@/lib/work";

/** One option per record, its id as the value and its name as the text. */
export function NamedOptions({
  records,
}: {
  records: { id: string; name: string }[];
}) {
  return records.map((r) => (
    <option key={r.id} value={r.id}>
      {r.name}
    </option>
  ));
}

/** A refused write in plain words; nothing while there is none. */
export function RefusalError({
  error,
  fallback,
}: {
  error: unknown;
  fallback: string;
}) {
  if (!error) return null;
  return <InlineError>{refusalText(error, fallback)}</InlineError>;
}

/** A form's Cancel and submit buttons. */
export function FormActions({
  onCancel,
  canSave,
  pending,
  children,
}: {
  onCancel: () => void;
  canSave: boolean;
  pending: boolean;
  children: ReactNode;
}) {
  return (
    <DialogActions>
      <Button variant="secondary" onClick={onCancel}>
        Cancel
      </Button>
      <Button type="submit" disabled={!canSave} loading={pending}>
        {children}
      </Button>
    </DialogActions>
  );
}

export function Group({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <fieldset className="space-y-2 rounded-lg border border-border-muted p-3">
      <legend className="px-1 text-xs font-medium text-muted-foreground">
        {title}
      </legend>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">{children}</div>
    </fieldset>
  );
}

export function TextField({
  label,
  value,
  onChange,
  type = "text",
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  type?: "text" | "number";
  placeholder?: string;
}) {
  return (
    <label className={fieldLabelClass}>
      {label}
      <input
        type={type}
        min={type === "number" ? 0 : undefined}
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        className={cn("w-full", baseInputClass)}
      />
    </label>
  );
}

export function DateInput({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
}) {
  return (
    <label className={fieldLabelClass}>
      {label}
      <input
        type="date"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className={cn("w-full", baseInputClass)}
      />
    </label>
  );
}

export function Select({
  label,
  value,
  onChange,
  disabled,
  children,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  disabled?: boolean;
  children: ReactNode;
}) {
  return (
    <label className={fieldLabelClass}>
      {label}
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        disabled={disabled}
        className={cn("w-full", selectInputClass)}
      >
        {children}
      </select>
    </label>
  );
}
