import { Plus, X } from "lucide-react";
import { useState } from "react";
import type { FirstViewStep, WorkItemResponse } from "@/api/generated/model";
import { useCreatePriorityList } from "@/api/generated/work/work";
import { Button } from "@/components/Button";
import { cn } from "@/lib/cn";
import { baseInputClass, selectInputClass } from "@/lib/input-styles";
import { useSaved } from "@/lib/query-keys";
import { isClosed } from "@/lib/work-visuals";
import { FormActions, RefusalError } from "./fields";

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
  const create = useCreatePriorityList(useSaved("work", onDone));
  const written = steps.filter((s) => s.text.trim());
  const update = (key: number, change: Partial<StepDraft>) =>
    setSteps((all) =>
      all.map((s) => (s.key === key ? { ...s, ...change } : s)),
    );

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
            <StepProjects
              step={step}
              number={index + 1}
              projects={projects}
              onChange={(itemIds) => update(step.key, { itemIds })}
            />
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
      <RefusalError error={create.error} fallback="Could not save the list" />
      <FormActions
        onCancel={onDone}
        canSave={written.length > 0}
        pending={create.isPending}
      >
        Save the list
      </FormActions>
    </form>
  );
}

/** A step's chosen projects, each removable, and a select to add an open project. */
function StepProjects({
  step,
  number,
  projects,
  onChange,
}: {
  step: StepDraft;
  number: number;
  projects: WorkItemResponse[];
  onChange: (itemIds: string[]) => void;
}) {
  const names = new Map(projects.map((p) => [p.id, p.title]));
  const choices = projects.filter(
    (p) => !isClosed(p) && !step.itemIds.includes(p.id),
  );
  return (
    <div className="space-y-2">
      {step.itemIds.length > 0 && (
        <ul className="flex flex-wrap gap-1.5">
          {step.itemIds.map((id) => {
            const title = names.get(id) ?? "A project";
            return (
              <li
                key={id}
                className="inline-flex items-center gap-1 rounded-full border border-primary bg-primary-muted py-0.5 pr-1 pl-2.5 text-xs text-primary-muted-foreground"
              >
                {title}
                <button
                  type="button"
                  onClick={() => onChange(step.itemIds.filter((x) => x !== id))}
                  aria-label={`Remove ${title} from step ${number}`}
                  className="rounded-full p-1 hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <X className="size-3" />
                </button>
              </li>
            );
          })}
        </ul>
      )}
      {choices.length > 0 && (
        <select
          value=""
          onChange={(e) => onChange([...step.itemIds, e.target.value])}
          aria-label={`Add a project to step ${number}`}
          className={cn("w-full", selectInputClass)}
        >
          <option value="">Add a project</option>
          {choices.map((p) => (
            <option key={p.id} value={p.id}>
              {p.title}
            </option>
          ))}
        </select>
      )}
    </div>
  );
}
