import { Check, FolderKanban, Plus } from "lucide-react";
import { useEffect, useState } from "react";
import { useLocation, useParams } from "react-router";
import type { ItemType, WorkItemResponse } from "@/api/generated/model";
import { useUpdateItem } from "@/api/generated/work/work";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { PageHeader } from "@/components/PageHeader";
import { PageEmpty, PageError, PageLoading } from "@/components/PageStates";
import { Pill } from "@/components/Pill";
import { ResponsiveDialog } from "@/components/ResponsiveDialog";
import { BackLink } from "@/components/work/BackLink";
import { DateForm } from "@/components/work/DateForm";
import { RefusalError } from "@/components/work/fields";
import { HistoryList } from "@/components/work/HistoryList";
import { ItemForm } from "@/components/work/ItemForm";
import { ItemTitle } from "@/components/work/ItemTitle";
import { LinksForm } from "@/components/work/LinksForm";
import { CostLines } from "@/components/work/PlanFigures";
import { StatePill } from "@/components/work/StatePill";
import { useWorkData } from "@/hooks/useWorkData";
import { cn } from "@/lib/cn";
import { formatDate, plural } from "@/lib/format";
import { useIdentityStore } from "@/lib/identity";
import { PAGE_PADDING } from "@/lib/layout";
import {
  DATE_KIND_LABELS,
  HEALTH_LABELS,
  itemPath,
  itemRowId,
  staleText,
  type TrackerIndex,
  TYPE_LABELS,
  useInvalidateWork,
} from "@/lib/work";

type Editing =
  | { kind: "change"; item: WorkItemResponse }
  | { kind: "dates"; item: WorkItemResponse }
  | { kind: "links"; item: WorkItemResponse }
  | { kind: "add"; type: ItemType; parentId: string }
  | null;

/** A dated fact for the page, or null when the date is unset. */
function dated(label: string, value: string | null, source?: string) {
  if (!value) return null;
  return `${label} ${formatDate(value)}${source ? ` (${source})` : ""}`;
}

/** Everything known about an item, in short phrases. */
function facts(item: WorkItemResponse, index: TrackerIndex): string[] {
  const name = (id: string | null) => (id ? index.names.get(id) : undefined);
  return [
    item.doer_party_id && `Done by ${name(item.doer_party_id)}`,
    item.waiting_on_party_id &&
      `Waiting on ${name(item.waiting_on_party_id)}${
        item.asked_on ? `, asked ${formatDate(item.asked_on)}` : ""
      }`,
    dated("Expected", item.expect_by),
    item.blocker_ids.length > 0 &&
      `Blocked by ${item.blocker_ids.map((b) => name(b) ?? "an item").join(", ")}`,
    item.place_ids.length > 0 &&
      `At ${item.place_ids.map((p) => name(p) ?? "a place").join(", ")}`,
    ...item.dates.map((d) =>
      dated(DATE_KIND_LABELS[d.kind], d.value, d.source),
    ),
    dated("Target", item.target),
    item.firm_due &&
      `Firm due ${formatDate(item.firm_due)}, set by ${name(
        item.firm_due_set_by_party_id,
      )}; a miss costs ${item.miss_cost}`,
    dated("Starts after", item.starts_after),
  ].filter((f): f is string => Boolean(f));
}

export function WorkProjectPage() {
  const { id = "" } = useParams();
  const { tracker, persons, index, isLoading, error, refetch } = useWorkData();
  const readerId = useIdentityStore((s) => s.currentPersonId);
  const [editing, setEditing] = useState<Editing>(null);
  const close = () => setEditing(null);
  const project = index.items.get(id);
  const lit = useRowFromHash(Boolean(tracker && project));

  return (
    <div className={cn("mx-auto max-w-3xl", PAGE_PADDING)}>
      <BackLink />
      {isLoading && <PageLoading label="Loading the project..." />}
      {!isLoading && !tracker && (
        <PageError error={error} onRetry={() => refetch()} />
      )}
      {tracker && !project && (
        <PageEmpty
          icon={<FolderKanban />}
          heading="No such project"
          description="It may have been merged into another. Go back to Work to find it."
        />
      )}
      {tracker && project && (
        <>
          <PageHeader
            icon={<FolderKanban className="size-6" />}
            title={project.title}
          />
          <div className="space-y-4 sm:space-y-6">
            <Card className="space-y-3">
              <div className="flex flex-wrap items-center gap-2">
                <StatePill state={project.state} />
                {project.health && (
                  <span className="text-sm text-muted-foreground">
                    {HEALTH_LABELS[project.health]}
                    {project.health === "not_known" &&
                      project.undated > 0 &&
                      `: ${plural("task", project.undated)} with no date`}
                  </span>
                )}
              </div>
              <p className="text-sm text-muted-foreground">
                {[
                  project.owner_person_id &&
                    `Owner ${index.names.get(project.owner_person_id)}`,
                  dated("Target", project.target),
                  dated("Forecast", project.forecast),
                ]
                  .filter(Boolean)
                  .join(" · ")}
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

            <Card as="section" aria-labelledby="work-items">
              <h2 id="work-items" className="font-medium text-foreground">
                Items
              </h2>
              <ItemRows
                index={index}
                parentId={project.id}
                lit={lit}
                onEdit={setEditing}
              />
            </Card>

            <CostLines
              itemId={project.id}
              empty="The plan model has no cost lines for this project."
            />

            <HistoryList recordId={project.id} names={index.names} />
          </div>
        </>
      )}

      <ResponsiveDialog
        open={editing?.kind === "change" || editing?.kind === "add"}
        onClose={close}
        title={
          editing?.kind === "add"
            ? `Add a ${TYPE_LABELS[editing.type].toLowerCase()}`
            : `Change ${editing && "item" in editing ? editing.item.title : ""}`
        }
      >
        {(editing?.kind === "change" || editing?.kind === "add") && (
          <ItemForm
            item={editing.kind === "change" ? editing.item : null}
            type={editing.kind === "add" ? editing.type : undefined}
            parentId={editing.kind === "add" ? editing.parentId : null}
            readerId={readerId}
            persons={persons}
            parties={tracker?.parties ?? []}
            onDone={close}
          />
        )}
      </ResponsiveDialog>
      <ResponsiveDialog
        open={editing?.kind === "dates"}
        onClose={close}
        title="Set a date"
      >
        {editing?.kind === "dates" && (
          <DateForm item={editing.item} onDone={close} />
        )}
      </ResponsiveDialog>
      <ResponsiveDialog
        open={editing?.kind === "links"}
        onClose={close}
        title="Blockers and places"
      >
        {editing?.kind === "links" && tracker && (
          <LinksForm
            item={index.items.get(editing.item.id) ?? editing.item}
            tracker={tracker}
            names={index.names}
            onDone={close}
          />
        )}
      </ResponsiveDialog>
    </div>
  );
}

/** How long a row opened from a link stays highlighted. */
const HIGHLIGHT_MS = 2000;

/**
 * Scrolls to the row the URL's hash names once the rows are drawn, and returns that row's
 * id while it is highlighted.
 */
function useRowFromHash(ready: boolean): string | null {
  const { hash } = useLocation();
  const target = hash.slice(1);
  const [lit, setLit] = useState<string | null>(null);
  useEffect(() => {
    if (!ready || !target) return;
    const row = document.getElementById(target);
    if (!row) return;
    row.scrollIntoView({ block: "center" });
    setLit(target);
    const timer = setTimeout(() => setLit(null), HIGHLIGHT_MS);
    return () => clearTimeout(timer);
  }, [ready, target]);
  return lit;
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
      <p className="mt-2 text-sm text-muted-foreground">
        Nothing under it yet. Add a task or a decision.
      </p>
    );
  }
  return (
    <ul className="mt-1 divide-y divide-border-muted">
      {rows.map(({ item, depth }) => {
        const stale = staleText(item.flags);
        const known = facts(item, index);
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
              <span className="flex min-w-0 items-center gap-1.5">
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
            {known.length > 0 && (
              <p className="text-sm text-muted-foreground">
                {known.join(" · ")}
              </p>
            )}
            {stale && (
              <p className="text-xs text-warning-muted-foreground">{stale}</p>
            )}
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
    </ul>
  );
}

/** Marks an open task done in one tap, with the default why. */
function DoneButton({ item }: { item: WorkItemResponse }) {
  const invalidate = useInvalidateWork();
  const update = useUpdateItem({ mutation: { onSuccess: invalidate } });
  return (
    <span className="ml-auto flex flex-col items-end gap-1">
      <Button
        size="sm"
        variant="secondary"
        className="min-h-11"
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
      <RefusalError error={update.error} fallback="Could not mark it done" />
    </span>
  );
}

function RowAction({
  label,
  item,
  onClick,
}: {
  label: string;
  item: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={`${label}: ${item}`}
      className="min-h-11 min-w-11 rounded-md px-2 text-sm font-medium text-primary hover:underline"
    >
      {label}
    </button>
  );
}
