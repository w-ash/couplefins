import { useState } from "react";
import { useSetDate } from "@/api/generated/home/home";
import type { DateKind, ItemDateResponse } from "@/api/generated/model";
import { DialogForm } from "@/components/Dialog";
import { FieldGroup, LabelOptions, Select, TextField } from "@/components/form";
import { DATE_KIND_LABELS } from "@/lib/home";
import { useSaved } from "@/lib/query-keys";
import { WhyField } from "./WhyField";

/** Set or move one of an item's dates, with its source. A date move needs a why. */
export function DateForm({
  item,
  onDone,
}: {
  item: { id: string; dates: ItemDateResponse[] };
  onDone: () => void;
}) {
  const [kind, setKind] = useState<DateKind>("finish");
  const current = item.dates.find((d) => d.kind === kind);
  const [value, setValue] = useState(current?.value ?? "");
  const [source, setSource] = useState(current?.source ?? "");
  const [why, setWhy] = useState("");
  const save = useSetDate(useSaved("home", onDone));
  const canSave = source.trim() !== "" && why.trim() !== "";

  function pick(next: DateKind) {
    const found = item.dates.find((d) => d.kind === next);
    setKind(next);
    setValue(found?.value ?? "");
    setSource(found?.source ?? "");
  }

  return (
    <DialogForm
      onSubmit={() =>
        save.mutate({
          itemId: item.id,
          kind,
          data: {
            value: value || null,
            source: source.trim(),
            why: why.trim(),
          },
        })
      }
      canSave={canSave}
      mutation={save}
      errorFallback="Could not save the date"
      submitLabel="Save the date"
      onCancel={onDone}
    >
      <FieldGroup>
        <Select
          label="Which date"
          value={kind}
          onChange={(v) => pick(v as DateKind)}
        >
          <LabelOptions labels={DATE_KIND_LABELS} />
        </Select>
        <TextField label="Date" type="date" value={value} onChange={setValue} />
      </FieldGroup>
      <TextField
        label="Source (where the date comes from)"
        value={source}
        onChange={setSource}
        placeholder="Email, a call, the plan"
      />
      <WhyField value={why} onChange={setWhy} needed />
    </DialogForm>
  );
}
