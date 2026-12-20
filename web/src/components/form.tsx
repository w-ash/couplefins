import {
  type ChangeEvent,
  cloneElement,
  type InputHTMLAttributes,
  type ReactElement,
  type ReactNode,
  useId,
} from "react";
import { errorText } from "@/api/client";
import { InlineError } from "@/components/InlineError";
import { PasswordInput } from "@/components/PasswordInput";
import { cn } from "@/lib/cn";
import { baseInputClass, selectInputClass } from "@/lib/input-styles";
import { getPasswordErrors, MIN_PASSWORD_LENGTH } from "@/lib/password";

type Control = ReactElement<{ id?: string; "aria-describedby"?: string }>;

/**
 * A label and one control, with an optional hint. Field gives the control its id and
 * links the hint to it. `inline` puts a short label beside the control, as the
 * transaction editors do.
 */
export function Field({
  label,
  hint,
  inline = false,
  children,
}: {
  label: string;
  hint?: ReactNode;
  inline?: boolean;
  children: Control;
}) {
  const id = useId();
  const hintId = `${id}-hint`;
  return (
    <div
      className={
        inline
          ? "flex items-center gap-2 text-sm text-muted-foreground"
          : "space-y-1"
      }
    >
      <label
        htmlFor={id}
        className={
          inline ? "w-16 shrink-0" : "block text-sm font-medium text-foreground"
        }
      >
        {label}
      </label>
      {cloneElement(
        children,
        hint ? { id, "aria-describedby": hintId } : { id },
      )}
      {hint && (
        <p
          id={hintId}
          className={cn("text-xs text-muted-foreground", inline && "italic")}
        >
          {hint}
        </p>
      )}
    </div>
  );
}

/** A labelled text input, or a two-row textarea when `multiline`. */
export function TextField({
  label,
  hint,
  value,
  onChange,
  multiline = false,
  className,
  ...input
}: Omit<InputHTMLAttributes<HTMLInputElement>, "value" | "onChange"> & {
  label: string;
  hint?: ReactNode;
  value: string;
  onChange: (value: string) => void;
  multiline?: boolean;
}) {
  const control = {
    value,
    onChange: (e: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
      onChange(e.target.value),
    className: cn("w-full", baseInputClass, className),
  };
  return (
    <Field label={label} hint={hint}>
      {multiline ? (
        <textarea rows={2} required={input.required} {...control} />
      ) : (
        <input {...input} {...control} />
      )}
    </Field>
  );
}

export function Select({
  label,
  hint,
  value,
  onChange,
  children,
}: {
  label: string;
  hint?: ReactNode;
  value: string;
  onChange: (value: string) => void;
  children: ReactNode;
}) {
  return (
    <Field label={label} hint={hint}>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className={cn("w-full", selectInputClass)}
      >
        {children}
      </select>
    </Field>
  );
}

/** Fields side by side from `sm` up; a title makes them a fieldset. */
export function FieldGroup({
  title,
  children,
}: {
  title?: string;
  children: ReactNode;
}) {
  const grid = (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">{children}</div>
  );
  if (!title) return grid;
  return (
    <fieldset className="space-y-2 rounded-lg border border-border-muted p-3">
      <legend className="px-1 text-xs font-medium text-muted-foreground">
        {title}
      </legend>
      {grid}
    </fieldset>
  );
}

/** One option per record, its id as the value and its name or title as the text. */
export function NamedOptions({
  records,
}: {
  records: ({ id: string } & ({ name: string } | { title: string }))[];
}) {
  return records.map((r) => (
    <option key={r.id} value={r.id}>
      {"name" in r ? r.name : r.title}
    </option>
  ));
}

/** One option per choice of a read; a choice of none has an empty value. */
export function Choices({
  choices,
}: {
  choices: { value: string | null; label: string }[];
}) {
  return choices.map((c) => (
    <option key={c.value} value={c.value ?? ""}>
      {c.label}
    </option>
  ));
}

/** One option per key of a label map, in its order. */
export function LabelOptions<K extends string>({
  labels,
}: {
  labels: Record<K, string>;
}) {
  return (Object.keys(labels) as K[]).map((k) => (
    <option key={k} value={k}>
      {labels[k]}
    </option>
  ));
}

/** A failed write in plain words; nothing while there is none. */
export function FormError({
  error,
  fallback,
}: {
  error: unknown;
  fallback: string;
}) {
  if (!error) return null;
  return <InlineError>{errorText(error, fallback)}</InlineError>;
}

/** A new password and its confirmation, with the length rule and a mismatch warning. */
export function NewPasswordFields({
  label,
  password,
  confirm,
  onPassword,
  onConfirm,
  disabled,
}: {
  label: string;
  password: string;
  confirm: string;
  onPassword: (value: string) => void;
  onConfirm: (value: string) => void;
  disabled?: boolean;
}) {
  const { tooShort, mismatch } = getPasswordErrors(password, confirm);
  return (
    <>
      <Field label={label} hint={`At least ${MIN_PASSWORD_LENGTH} characters.`}>
        <PasswordInput
          value={password}
          onChange={onPassword}
          disabled={disabled}
          hasError={tooShort}
        />
      </Field>
      <Field label="Confirm password">
        <PasswordInput
          value={confirm}
          onChange={onConfirm}
          disabled={disabled}
          hasError={mismatch}
        />
      </Field>
      {mismatch && <InlineError>Passwords don't match</InlineError>}
    </>
  );
}
