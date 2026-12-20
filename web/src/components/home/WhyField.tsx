import { TextField } from "@/components/form";

/** The why every Home write records: required when `needed`, otherwise optional. */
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
