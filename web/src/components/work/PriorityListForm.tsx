import { Plus, X } from "lucide-react";
import { useState } from "react";
import type { FirstViewStep, WorkItemResponse } from "@/api/generated/model";
import { useCreatePriorityList } from "@/api/generated/work/work";
import { Button } from "@/components/Button";
import { InlineError } from "@/components/InlineError";
import { DialogActions } from "@/components/ResponsiveDialog";
import { cn } from "@/lib/cn";
import { baseInputClass } from "@/lib/input-styles";
import { refusalText, useInvalidateWork } from "@/lib/work";

interface StepDraft {
  key: number;
  text: string;
  itemIds: string[];
}

let nextKey = 0;
const draft = (text = "", itemIds: string[] = []): StepDraft => ({
  key: nextKey++,
  text,
  itemIds,
});

/** A new priority list: steps in the writer's own words, each naming projects. */
export function PriorityListForm({
  shown,
  projects,
  onDone,
}: {
  shown: FirstViewStep[];
  projects: WorkItemResponse[];
  onDone: () => void;
}) {
  const invalidate = useInvalidateWork();
  const [steps, setSteps] = useState<StepDraft[]>(() =>
    shown.length
      ? shown.map((s) =>
          draft(
            s.text,
            s.projects.map((p) => p.id),
          ),
        )
      : [draft()],
  );
  const create = useCreatePriorityList({
    mutation: {
      onSuccess: () => {
        invalidate();
        onDone();
      },
    },
  });
  const written = steps.filter((s) => s.text.trim());
  const update = (key: number, change: Partial<StepDraft>) =>
    setSteps((all) =>
      all.map((s) => (s.key === key ? { ...s, ...change } : s)),
    );
  const toggle = (step: StepDraft, id: string) =>
    update(step.key, {
      itemIds: step.itemIds.includes(id)
        ? step.itemIds.filter((x) => x !== id)
        : [...step.itemIds, id],
    });

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!written.length || create.isPending) return;
    create.mutate({
      data: {
        steps: written.map((s) => ({
          text: s.text.trim(),
          item_ids: s.itemIds,
        })),
      },
    });
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <p className="text-sm text-muted-foreground">
        Saving writes a new list; it replaces the one shown.
      </p>
      <ol className="space-y-4">
        {steps.map((step, index) => (
          <li key={step.key} className="space-y-2">
            <div className="flex items-center gap-2">
              <input
                value={step.text}
                onChange={(e) => update(step.key, { text: e.target.value })}
                aria-label={`Step ${index + 1}`}
                placeholder="In your own words"
                className={cn("w-full", baseInputClass)}
              />
              {steps.length > 1 && (
                <button
                  type="button"
                  onClick={() =>
                    setSteps((all) => all.filter((s) => s.key !== step.key))
                  }
                  aria-label={`Remove step ${index + 1}`}
                  className="rounded-md p-2 text-muted-foreground hover:text-foreground"
                >
                  <X className="size-4" />
                </button>
              )}
            </div>
            {projects.length > 0 && (
              <fieldset className="flex flex-wrap gap-1.5">
                <legend className="sr-only">
                  Projects for step {index + 1}
                </legend>
                {projects.map((p) => {
                  const on = step.itemIds.includes(p.id);
                  return (
                    <button
                      key={p.id}
                      type="button"
                      aria-pressed={on}
                      onClick={() => toggle(step, p.id)}
                      className={cn(
                        "rounded-full border px-2.5 py-1 text-xs transition-colors duration-150",
                        on
                          ? "border-primary bg-primary-muted text-primary-muted-foreground"
                          : "border-border text-muted-foreground hover:bg-muted",
                      )}
                    >
                      {p.title}
                    </button>
                  );
                })}
              </fieldset>
            )}
          </li>
        ))}
      </ol>
      <Button
        variant="secondary"
        size="sm"
        icon={<Plus className="size-4" />}
        onClick={() => setSteps((all) => [...all, draft()])}
      >
        Add a step
      </Button>
      {create.isError && (
        <InlineError>
          {refusalText(create.error, "Could not save the list")}
        </InlineError>
      )}
      <DialogActions>
        <Button variant="secondary" onClick={onDone}>
          Cancel
        </Button>
        <Button
          type="submit"
          disabled={!written.length}
          loading={create.isPending}
        >
          Save the list
        </Button>
      </DialogActions>
    </form>
  );
}
