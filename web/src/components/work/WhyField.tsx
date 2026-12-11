import { TextField } from "@/components/form";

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
  return (
    <TextField
      label={`Why (${needed ? "needed" : "optional"})`}
      hint="Kept with the change in the item's history."
      value={value}
      onChange={onChange}
      required={needed}
      multiline
    />
  );
}

/** The why to send: the one written, or a plain default when none is needed. */
export function whyOrDefault(why: string, fallback: string): string {
  return why.trim() || fallback;
}
