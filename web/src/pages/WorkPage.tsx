import { Inbox, ListChecks, Network, Plus } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import type { FirstViewResponse } from "@/api/generated/model";
import { useGetFirstView } from "@/api/generated/work/work";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { PageHeader } from "@/components/PageHeader";
import { PageError, PageLoading } from "@/components/PageStates";
import { ResponsiveDialog } from "@/components/ResponsiveDialog";
import { CaptureList } from "@/components/work/CaptureList";
import { FirstViewSection } from "@/components/work/FirstViewSection";
import { ItemForm } from "@/components/work/ItemForm";
import { PriorityListForm } from "@/components/work/PriorityListForm";
import { WorkLine } from "@/components/work/WorkLine";
import { useWorkData } from "@/hooks/useWorkData";
import { cn } from "@/lib/cn";
import { formatShortDate, plural } from "@/lib/format";
import { useIdentityStore } from "@/lib/identity";
import { actionLinkClass } from "@/lib/input-styles";
import { PAGE_PADDING } from "@/lib/layout";

type OpenForm = "list" | "project" | null;

export function WorkPage() {
  const { data: res, isLoading, error, refetch } = useGetFirstView();
  const view = res?.status === 200 ? res.data : undefined;
  const { tracker, persons, index } = useWorkData();
  const readerId = useIdentityStore((s) => s.currentPersonId);
  const [form, setForm] = useState<OpenForm>(null);
  const close = () => setForm(null);

  return (
    <div className={cn("mx-auto max-w-3xl", PAGE_PADDING)}>
      <PageHeader icon={<ListChecks className="size-6" />} title="Work">
        <div>
          <Button
            variant="secondary"
            size="sm"
            icon={<Plus className="size-4" />}
            onClick={() => setForm("project")}
          >
            Add a project
          </Button>
        </div>
      </PageHeader>

      {isLoading && <PageLoading label="Loading the work..." />}
      {!isLoading && !view && (
        <PageError error={error} onRetry={() => refetch()} />
      )}
      {view && (
        <div className="space-y-4 sm:space-y-6">
          <ReviewNotice view={view} />
          <CaptureList captures={view.captures} projects={index.projects} />
          <Priorities
            view={view}
            writer={
              persons.find((p) => p.id === view.priority_list_writer_id)?.name
            }
            onWrite={() => setForm("list")}
          />
          <FirstViewSection
            id="work-decisions"
            title="Decisions due"
            empty="No decision is waiting."
            section={view.decisions_due}
            whenLabel="Decide by"
          />
          <FirstViewSection
            id="work-mine"
            title="Yours to do"
            empty="Nothing of yours is ready or late."
            section={view.mine}
            whenLabel="Due"
          />
          <FirstViewSection
            id="work-waiting"
            title="Waiting on someone"
            empty="Nothing waits on anyone."
            section={view.waiting}
            whenLabel="Expected"
            detailLabel="Waiting on"
          />
          <FirstViewSection
            id="work-firm"
            title="Firm dues"
            empty="No firm dues."
            section={view.firm_dues}
            whenLabel="Due"
            detailLabel="Set by"
          />
          <nav aria-label="More work" className="flex flex-wrap gap-2">
            <Link to="/work/map" className={actionLinkClass}>
              <Network className="size-4" />
              Map, timeline, areas, places
            </Link>
            <Link to="/work/review" className={actionLinkClass}>
              <Inbox className="size-4" />
              Review agent changes
            </Link>
            <Link to="/work/records" className={actionLinkClass}>
              Parties and places
            </Link>
            <Link to="/work/areas" className={actionLinkClass}>
              Areas
            </Link>
          </nav>
        </div>
      )}

      <ResponsiveDialog
        open={form === "list"}
        onClose={close}
        title="Write a new priority list"
      >
        {view && (
          <PriorityListForm
            shown={view.steps}
            projects={index.projects}
            onDone={close}
          />
        )}
      </ResponsiveDialog>
      <ResponsiveDialog
        open={form === "project"}
        onClose={close}
        title="Add a project"
      >
        <ItemForm
          item={null}
          type="project"
          readerId={readerId}
          persons={persons}
          parties={tracker?.parties ?? []}
          onDone={close}
        />
      </ResponsiveDialog>
    </div>
  );
}

/** Held and agent changes waiting on the reader, linked to the review page. */
function ReviewNotice({ view }: { view: FirstViewResponse }) {
  if (view.held === 0 && view.agent_changes === 0) return null;
  const parts = [
    view.held > 0 && `${plural("change", view.held)} held for you`,
    view.agent_changes > 0 &&
      `${plural("agent change", view.agent_changes)} on your items`,
  ].filter(Boolean);
  return (
    <Link
      to="/work/review"
      className="flex items-center justify-between gap-3 rounded-lg border border-warning-border bg-warning-muted px-4 py-3 text-sm text-warning-muted-foreground"
    >
      <span className="flex items-center gap-2">
        <Inbox className="size-4 shrink-0" aria-hidden />
        {parts.join(" · ")}
      </span>
      <span className="font-medium underline">Review</span>
    </Link>
  );
}

function Priorities({
  view,
  writer,
  onWrite,
}: {
  view: FirstViewResponse;
  writer: string | undefined;
  onWrite: () => void;
}) {
  return (
    <Card as="section" aria-labelledby="work-priorities">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 id="work-priorities" className="font-medium text-foreground">
            Priorities
          </h2>
          {view.priority_list_written_at && (
            <p className="text-xs text-muted-foreground">
              {[writer, formatShortDate(view.priority_list_written_at)]
                .filter(Boolean)
                .join(" · ")}
            </p>
          )}
        </div>
        <Button variant="secondary" size="sm" onClick={onWrite}>
          Write a new list
        </Button>
      </div>
      {view.steps.length === 0 ? (
        <p className="mt-2 text-sm text-muted-foreground">
          No priority list yet. Write one to order this page.
        </p>
      ) : (
        <ol className="mt-2 space-y-2">
          {view.steps.map((step) => (
            <li key={step.position}>
              <p className="text-sm text-foreground">
                <span className="mr-1.5 tabular-nums text-muted-foreground">
                  {step.position}.
                </span>
                {step.text}
              </p>
              {step.projects.length > 0 && (
                <ul className="ml-5 divide-y divide-border-muted">
                  {step.projects.map((line) => (
                    <WorkLine key={line.id} line={line} />
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ol>
      )}
    </Card>
  );
}
