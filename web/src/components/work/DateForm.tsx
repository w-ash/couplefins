import { useState } from "react";
import type { DateKind, WorkItemResponse } from "@/api/generated/model";
import { useSetDate } from "@/api/generated/work/work";
import { cn } from "@/lib/cn";
import { baseInputClass, fieldLabelClass } from "@/lib/input-styles";
import { DATE_KIND_LABELS, useWorkSaved } from "@/lib/work";
import { DateInput, FormActions, RefusalError, Select } from "./fields";
import { DATE_MOVE, WhyField } from "./WhyField";

const KINDS = Object.keys(DATE_KIND_LABELS) as DateKind[];

/** Set or move one of an item's dates, with its source. A date move needs a why. */
export function DateForm({
  item,
  onDone,
}: {
  item: WorkItemResponse;
  onDone: () => void;
}) {
  const [kind, setKind] = useState<DateKind>("finish");
  const current = item.dates.find((d) => d.kind === kind);
  const [value, setValue] = useState(current?.value ?? "");
  const [source, setSource] = useState(current?.source ?? "");
  const [why, setWhy] = useState("");
  const save = useSetDate(useWorkSaved(onDone));
  const canSave = source.trim() !== "" && why.trim() !== "";

  function pick(next: DateKind) {
    const found = item.dates.find((d) => d.kind === next);
    setKind(next);
    setValue(found?.value ?? "");
    setSource(found?.source ?? "");
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!canSave || save.isPending) return;
    save.mutate({
      itemId: item.id,
      kind,
      data: { value: value || null, source: source.trim(), why: why.trim() },
    });
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Select
          label="Which date"
          value={kind}
          onChange={(v) => pick(v as DateKind)}
        >
          {KINDS.map((k) => (
            <option key={k} value={k}>
              {DATE_KIND_LABELS[k]}
            </option>
          ))}
        </Select>
        <DateInput label="Date" value={value} onChange={setValue} />
      </div>
      <label className={fieldLabelClass}>
        Source (where the date comes from)
        <input
          value={source}
          onChange={(e) => setSource(e.target.value)}
          placeholder="Email, a call, the plan"
          className={cn("w-full", baseInputClass)}
        />
      </label>
      <WhyField value={why} onChange={setWhy} need={DATE_MOVE} />
      <RefusalError error={save.error} fallback="Could not save the date" />
      <FormActions onCancel={onDone} canSave={canSave} pending={save.isPending}>
        Save the date
      </FormActions>
    </form>
  );
}
