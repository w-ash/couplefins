import { useState } from "react";
import type { WorkItemResponse } from "@/api/generated/model";
import {
  useChooseOptions,
  useConfirmDecision,
  useReopenDecision,
} from "@/api/generated/work/work";
import { DialogForm } from "@/components/Dialog";
import { TextField } from "@/components/form";
import { useSaved } from "@/lib/query-keys";
import { WhyField } from "./WhyField";

/**
 * Record a choice: the options picked on the page, an outcome in words, and a why.
 * The chosen options' work turns on and the rest drop.
 */
export function ChooseForm({
  decision,
  options,
  chosen,
  onDone,
}: {
  decision: WorkItemResponse;
  options: WorkItemResponse[];
  chosen: string[];
  onDone: () => void;
}) {
  const [outcome, setOutcome] = useState("");
  const [why, setWhy] = useState("");
  const choose = useChooseOptions(useSaved("work", onDone));
  const picked = options.filter((o) => chosen.includes(o.id));
  const canSave =
    why.trim() !== "" &&
    (options.length ? picked.length > 0 : outcome.trim() !== "");
  return (
    <DialogForm
      onSubmit={() =>
        choose.mutate({
          decisionId: decision.id,
          data: {
            option_ids: picked.map((o) => o.id),
            outcome: outcome.trim() || null,
            why: why.trim(),
          },
        })
      }
      canSave={canSave}
      mutation={choose}
      errorFallback="Could not record the choice"
      submitLabel="Record the choice"
      onCancel={onDone}
    >
      {picked.length > 0 && (
        <p className="text-sm text-foreground">
          Your choice: {picked.map((o) => o.title).join(", ")}
        </p>
      )}
      <TextField
        label={
          options.length ? "Outcome in words (optional)" : "Outcome in words"
        }
        value={outcome}
        onChange={setOutcome}
      />
      <WhyField value={why} onChange={setWhy} needed />
    </DialogForm>
  );
}

/**
 * Confirm a decided decision (the other person agrees), or reopen a settled one.
 * `onSaved` runs before `onDone` when the change saves.
 */
export function SettleForm({
  decision,
  action,
  onSaved,
  onDone,
}: {
  decision: WorkItemResponse;
  action: "confirm" | "reopen";
  onSaved?: () => void;
  onDone: () => void;
}) {
  const [why, setWhy] = useState("");
  const saved = useSaved("work", () => {
    onSaved?.();
    onDone();
  });
  const confirm = useConfirmDecision(saved);
  const reopen = useReopenDecision(saved);
  const mutation = action === "confirm" ? confirm : reopen;
  return (
    <DialogForm
      onSubmit={() =>
        mutation.mutate({
          decisionId: decision.id,
          data: { option_ids: [], why: why.trim() },
        })
      }
      canSave={why.trim() !== ""}
      mutation={mutation}
      errorFallback="Could not save the change"
      submitLabel={action === "confirm" ? "Confirm" : "Reopen"}
      onCancel={onDone}
    >
      {action === "reopen" && (
        <p className="text-sm text-muted-foreground">
          The options go back to open; work not started waits on the choice
          again.
        </p>
      )}
      <WhyField value={why} onChange={setWhy} needed />
    </DialogForm>
  );
}
