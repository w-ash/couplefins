import { useState } from "react";
import type { WorkItemResponse } from "@/api/generated/model";
import {
  useChooseOptions,
  useConfirmDecision,
  useReopenDecision,
} from "@/api/generated/work/work";
import { Button } from "@/components/Button";
import { InlineError } from "@/components/InlineError";
import { cn } from "@/lib/cn";
import { baseInputClass, fieldLabelClass } from "@/lib/input-styles";
import { refusalText, useInvalidateWork } from "@/lib/work";
import { WhyField } from "./WhyField";

/** Record a choice: pick one or pick any, with a why. The other options drop. */
export function ChooseForm({
  decision,
  options,
}: {
  decision: WorkItemResponse;
  options: WorkItemResponse[];
}) {
  const invalidate = useInvalidateWork();
  const [chosen, setChosen] = useState<string[]>([]);
  const [outcome, setOutcome] = useState("");
  const [why, setWhy] = useState("");
  const choose = useChooseOptions({
    mutation: {
      onSuccess: () => {
        invalidate();
        setChosen([]);
        setWhy("");
      },
    },
  });
  const one = decision.pick !== "any";
  const canSave =
    why.trim() !== "" &&
    (options.length ? chosen.length > 0 : outcome.trim() !== "");
  const toggle = (id: string) =>
    setChosen((c) =>
      one ? [id] : c.includes(id) ? c.filter((x) => x !== id) : [...c, id],
    );

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!canSave || choose.isPending) return;
    choose.mutate({
      decisionId: decision.id,
      data: {
        option_ids: chosen,
        outcome: outcome.trim() || null,
        why: why.trim(),
      },
    });
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      {options.length > 0 && (
        <fieldset className="space-y-1.5">
          <legend className="mb-1 text-sm font-medium text-foreground">
            {one ? "Pick one" : "Pick any"}
          </legend>
          {options.map((o) => (
            <label
              key={o.id}
              className="flex min-h-11 items-center gap-2.5 rounded-lg border border-border-muted px-3 text-sm"
            >
              <input
                type={one ? "radio" : "checkbox"}
                name={`choose-${decision.id}`}
                checked={chosen.includes(o.id)}
                onChange={() => toggle(o.id)}
                className="size-4"
              />
              {o.title}
            </label>
          ))}
        </fieldset>
      )}
      <label className={fieldLabelClass}>
        {options.length ? "Outcome in words (optional)" : "Outcome in words"}
        <input
          value={outcome}
          onChange={(e) => setOutcome(e.target.value)}
          className={cn("w-full", baseInputClass)}
        />
      </label>
      <WhyField value={why} onChange={setWhy} need="kept with the choice" />
      {choose.isError && (
        <InlineError>
          {refusalText(choose.error, "Could not record the choice")}
        </InlineError>
      )}
      <div className="flex justify-end">
        <Button type="submit" disabled={!canSave} loading={choose.isPending}>
          Record the choice
        </Button>
      </div>
    </form>
  );
}

/** Confirm a decided decision (the other person agrees), or reopen it. */
export function DecisionActions({ decision }: { decision: WorkItemResponse }) {
  const invalidate = useInvalidateWork();
  const [why, setWhy] = useState("");
  const done = {
    mutation: {
      onSuccess: () => {
        invalidate();
        setWhy("");
      },
    },
  };
  const confirm = useConfirmDecision(done);
  const reopen = useReopenDecision(done);
  const failed = [confirm, reopen].find((m) => m.isError);
  const data = { option_ids: [], why: why.trim() };
  return (
    <div className="space-y-3">
      <WhyField value={why} onChange={setWhy} need="needed" />
      {failed && (
        <InlineError>
          {refusalText(failed.error, "Could not save the change")}
        </InlineError>
      )}
      <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
        <Button
          variant="secondary"
          disabled={!why.trim()}
          loading={reopen.isPending}
          onClick={() => reopen.mutate({ decisionId: decision.id, data })}
        >
          Reopen
        </Button>
        {decision.status === "decided" && (
          <Button
            disabled={!why.trim()}
            loading={confirm.isPending}
            onClick={() => confirm.mutate({ decisionId: decision.id, data })}
          >
            Confirm
          </Button>
        )}
      </div>
    </div>
  );
}
