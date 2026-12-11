import { Check, FolderKanban, Plus } from "lucide-react";
import { useState } from "react";
import { useParams } from "react-router";
import type { ItemType, WorkItemResponse } from "@/api/generated/model";
import { useUpdateItem } from "@/api/generated/work/work";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { Dialog } from "@/components/Dialog";
import { FormError } from "@/components/form";
import { Loaded, Page } from "@/components/Page";
import { Pill } from "@/components/Pill";
import { Section, SectionEmpty, SectionList } from "@/components/Section";
import { DateForm } from "@/components/work/DateForm";
import { HistoryList } from "@/components/work/HistoryList";
import { ItemForm } from "@/components/work/ItemForm";
import { ItemTitle } from "@/components/work/ItemTitle";
import { LinksForm } from "@/components/work/LinksForm";
import { CostLines } from "@/components/work/PlanFigures";
import { RowAction } from "@/components/work/RowAction";
import { HealthPill, StatePill } from "@/components/work/StatePill";
import { StaleNote } from "@/components/work/StatusMeta";
import { useRowFromHash } from "@/hooks/useRowFromHash";
import { useWorkData } from "@/hooks/useWorkData";
import { cn } from "@/lib/cn";
import { dotted, plural } from "@/lib/format";
import { useSaved } from "@/lib/query-keys";
import {
  dated,
  itemFacts,
  itemPath,
  itemRowId,
  type TrackerIndex,
  TYPE_LABELS,
  WORK_BACK,
} from "@/lib/work";

type Editing =
  | { kind: "change"; item: WorkItemResponse }
  | { kind: "dates"; item: WorkItemResponse }
  | { kind: "links"; item: WorkItemResponse }
  | { kind: "add"; type: ItemType; parentId: string }
  | null;

function editTitle(editing: Editing): string {
  switch (editing?.kind) {
    case "add":
      return `Add a ${TYPE_LABELS[editing.type].toLowerCase()}`;
    case "change":
      return `Change ${editing.item.title}`;
    case "dates":
      return "Set a date";
    case "links":
      return "Blockers and places";
    case undefined:
      return "";
  }
}

export function WorkProjectPage() {
  const { id = "" } = useParams();
  const { tracker, index, isLoading, error, refetch } = useWorkData();
  const [editing, setEditing] = useState<Editing>(null);
  const close = () => setEditing(null);
  const project = index.items.get(id);
  const lit = useRowFromHash(Boolean(tracker && project));

  return (
    <Page
      width="4xl"
      icon={<FolderKanban className="size-6" />}
      title={project?.title}
      back={WORK_BACK}
    >
      <Loaded
        query={{ data: project, isLoading, error, refetch }}
        label="Loading the project..."
        notFound={{
          icon: <FolderKanban />,
          heading: "No such project",
          description:
            "It may have been merged into another. Go back to Work to find it.",
        }}
      >
        {(project) => (
          <div className="space-y-4 sm:space-y-6">
            <Card className="space-y-3">
              <div className="flex flex-wrap items-center gap-2">
                <StatePill state={project.state} />
                {project.health && <HealthPill health={project.health} />}
                {project.health === "not_known" && project.undated > 0 && (
                  <span className="text-sm text-muted-foreground">
                    {plural("task", project.undated)} with no date
                  </span>
                )}
              </div>
              <p className="text-sm text-muted-foreground">
                {dotted(
                  project.owner_person_id &&
                    `Owner ${index.names.get(project.owner_person_id)}`,
                  dated("Target", project.target),
                  dated("Forecast", project.forecast),
                )}
              </p>
              {project.notes && (
                <p className="whitespace-pre-line text-sm text-foreground">
                  {project.notes}
                </p>
              )}
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => setEditing({ kind: "change", item: project })}
                >
                  Change the project
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  icon={<Plus className="size-4" />}
                  onClick={() =>
                    setEditing({
                      kind: "add",
                      type: "task",
                      parentId: project.id,
                    })
                  }
                >
                  Add a task
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  icon={<Plus className="size-4" />}
                  onClick={() =>
                    setEditing({
                      kind: "add",
                      type: "decision",
                      parentId: project.id,
                    })
                  }
                >
                  Add a decision
                </Button>
              </div>
            </Card>

            <Section id="work-items" title="Items">
              <ItemRows
                index={index}
                parentId={project.id}
                lit={lit}
                onEdit={setEditing}
              />
            </Section>

            <CostLines
              itemId={project.id}
              empty="The plan model has no cost lines for this project."
            />

            <HistoryList recordId={project.id} names={index.names} />
          </div>
        )}
      </Loaded>

      <Dialog
        open={editing !== null}
        onClose={close}
        title={editTitle(editing)}
      >
        {(editing?.kind === "change" || editing?.kind === "add") && (
          <ItemForm
            item={editing.kind === "change" ? editing.item : null}
            type={editing.kind === "add" ? editing.type : undefined}
            parentId={editing.kind === "add" ? editing.parentId : null}
            onDone={close}
          />
        )}
        {editing?.kind === "dates" && (
          <DateForm item={editing.item} onDone={close} />
        )}
        {editing?.kind === "links" && tracker && (
          <LinksForm
            item={index.items.get(editing.item.id) ?? editing.item}
            tracker={tracker}
            names={index.names}
            onDone={close}
          />
        )}
      </Dialog>
    </Page>
  );
}

function ItemRows({
  index,
  parentId,
  lit,
  onEdit,
}: {
  index: TrackerIndex;
  parentId: string;
  lit: string | null;
  onEdit: (editing: Editing) => void;
}) {
  const rows = index
    .descendants(parentId)
    .filter(({ item }) => item.status !== "merged");
  if (rows.length === 0) {
    return (
      <SectionEmpty>
        Nothing under it yet. Add a task or a decision.
      </SectionEmpty>
    );
  }
  return (
    <SectionList>
      {rows.map(({ item, depth }) => {
        const known = itemFacts(item, index);
        return (
          <li
            key={item.id}
            id={itemRowId(item.id)}
            className={cn(
              "space-y-1 py-2.5 transition-colors duration-300",
              lit === itemRowId(item.id) &&
                "rounded-sm bg-primary-muted ring-8 ring-primary-muted",
            )}
            style={{ paddingLeft: `${Math.min(depth, 3) * 1}rem` }}
          >
            <div className="flex items-start justify-between gap-3">
              <span className="flex min-w-0 items-baseline gap-1.5">
                {item.type !== "task" && <Pill>{TYPE_LABELS[item.type]}</Pill>}
                <ItemTitle
                  path={item.type === "decision" ? itemPath(item) : null}
                  className="font-medium"
                >
                  {item.title}
                </ItemTitle>
              </span>
              <StatePill state={item.state} />
            </div>
            {known && <p className="text-sm text-muted-foreground">{known}</p>}
            <StaleNote flags={item.flags} />
            <div className="flex flex-wrap items-center gap-1">
              <RowAction
                label="Change"
                item={item.title}
                onClick={() => onEdit({ kind: "change", item })}
              />
              <RowAction
                label="Dates"
                item={item.title}
                onClick={() => onEdit({ kind: "dates", item })}
              />
              <RowAction
                label="Links"
                item={item.title}
                onClick={() => onEdit({ kind: "links", item })}
              />
              {item.type === "task" && item.status === "open" && (
                <DoneButton item={item} />
              )}
            </div>
          </li>
        );
      })}
    </SectionList>
  );
}

/** Marks an open task done in one tap, with the default why. */
function DoneButton({ item }: { item: WorkItemResponse }) {
  const update = useUpdateItem(useSaved("work"));
  return (
    <span className="ml-auto flex flex-col items-end gap-1">
      <Button
        size="sm"
        variant="secondary"
        icon={<Check className="size-4" />}
        loading={update.isPending}
        aria-label={`Done: ${item.title}`}
        onClick={() =>
          update.mutate({
            itemId: item.id,
            data: {
              changes: { status: "done" },
              expect: { status: item.status },
              why: "Marked done on the Work page",
            },
          })
        }
      >
        Done
      </Button>
      <FormError error={update.error} fallback="Could not mark it done" />
    </span>
  );
}
