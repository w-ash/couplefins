import { Plus, Signpost } from "lucide-react";
import { useState } from "react";
import { useParams } from "react-router";
import type { WorkItemResponse } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { InlineSuccess } from "@/components/InlineSuccess";
import { PageHeader } from "@/components/PageHeader";
import { PageEmpty, PageError, PageLoading } from "@/components/PageStates";
import { Pill } from "@/components/Pill";
import { ResponsiveDialog } from "@/components/ResponsiveDialog";
import { SectionHeader } from "@/components/SectionHeader";
import { BackLink } from "@/components/work/BackLink";
import { ChooseForm, DecisionActions } from "@/components/work/DecisionForms";
import { DecisionTree } from "@/components/work/DecisionTree";
import { HistoryList } from "@/components/work/HistoryList";
import { ItemForm } from "@/components/work/ItemForm";
import { CostLines } from "@/components/work/PlanFigures";
import { StatePill } from "@/components/work/StatePill";
import { StaleNote } from "@/components/work/StatusMeta";
import { useWorkData } from "@/hooks/useWorkData";
import { cn } from "@/lib/cn";
import { formatDate } from "@/lib/format";
import { useIdentityStore } from "@/lib/identity";
import { PAGE_PADDING } from "@/lib/layout";
import { itemPath, type TrackerIndex } from "@/lib/work";

type Editing = "change" | "option" | null;

/** Who settles a decision, in words. */
function decider(decision: WorkItemResponse, index: TrackerIndex): string {
  if (!decision.decided_by) return "Either of us decides";
  if (decision.decided_by === "both") return "Both of us decide";
  return `${index.names.get(decision.decided_by) ?? "One of us"} decides`;
}

export function WorkDecisionPage() {
  const { id = "" } = useParams();
  const { tracker, persons, index, isLoading, error, refetch } = useWorkData();
  const readerId = useIdentityStore((s) => s.currentPersonId);
  const [editing, setEditing] = useState<Editing>(null);
  const [recorded, setRecorded] = useState<string | null>(null);
  const close = () => setEditing(null);
  const decision = index.items.get(id);
  const options = decision
    ? index.children(decision.id).filter((i) => i.type === "option")
    : [];
  const project = decision?.parent_id
    ? index.items.get(decision.parent_id)
    : undefined;
  const choosing =
    decision && ["open", "on_hold", "decided"].includes(decision.status);
  const settled = decision && ["decided", "final"].includes(decision.status);

  return (
    <div className={cn("mx-auto max-w-4xl", PAGE_PADDING)}>
      <BackLink
        to={project ? (itemPath(project) ?? undefined) : undefined}
        label={project?.title}
      />
      {isLoading && <PageLoading label="Loading the decision..." />}
      {!isLoading && !tracker && (
        <PageError error={error} onRetry={() => refetch()} />
      )}
      {tracker && !decision && (
        <PageEmpty
          icon={<Signpost />}
          heading="No such decision"
          description="It may have been merged into another. Go back to Work to find it."
        />
      )}
      {tracker && decision && (
        <>
          <PageHeader
            icon={<Signpost className="size-6" />}
            title={decision.title}
          />
          <div className="space-y-4 sm:space-y-6">
            <Card className="space-y-3">
              <div className="flex flex-wrap items-center gap-2">
                <StatePill state={decision.state} />
                <span className="text-sm text-muted-foreground">
                  {decision.pick === "any" ? "Pick any" : "Pick one"}
                </span>
              </div>
              <p className="text-sm text-muted-foreground">
                {[
                  decision.decide_by &&
                    `Decide by ${formatDate(decision.decide_by)}`,
                  decider(decision, index),
                  decision.owner_person_id &&
                    `Owner ${index.names.get(decision.owner_person_id)}`,
                  decision.fallback_option_id &&
                    `Fallback ${index.names.get(decision.fallback_option_id)}`,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
              {decision.outcome && (
                <p className="text-sm text-foreground">
                  Outcome: {decision.outcome}
                </p>
              )}
              <StaleNote flags={decision.flags} />
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => setEditing("change")}
                >
                  Change the decision
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  icon={<Plus className="size-4" />}
                  onClick={() => setEditing("option")}
                >
                  Add an option
                </Button>
              </div>
            </Card>

            <Card as="section" aria-labelledby="work-options">
              <SectionHeader id="work-options" title="Options" />
              {options.length === 0 ? (
                <p className="mt-2 text-sm text-muted-foreground">
                  No options yet. Add one, or record the outcome in words.
                </p>
              ) : (
                <ul className="mt-1 divide-y divide-border-muted">
                  {options.map((option) => (
                    <OptionRow
                      key={option.id}
                      option={option}
                      fallback={option.id === decision.fallback_option_id}
                      index={index}
                    />
                  ))}
                </ul>
              )}
            </Card>

            {choosing && (
              <Card
                as="section"
                aria-labelledby="work-choose"
                className="space-y-3"
              >
                <SectionHeader
                  id="work-choose"
                  title={
                    decision.status === "decided" ? "Choose again" : "Choose"
                  }
                />
                <ChooseForm
                  decision={decision}
                  options={options}
                  onRecorded={setRecorded}
                />
              </Card>
            )}
            {settled && (
              <Card
                as="section"
                aria-labelledby="work-settle"
                className="space-y-3"
              >
                <SectionHeader
                  id="work-settle"
                  title={
                    decision.status === "decided"
                      ? "Confirm or reopen"
                      : "Reopen"
                  }
                />
                {recorded && (
                  <InlineSuccess>Recorded: {recorded}</InlineSuccess>
                )}
                <DecisionActions decision={decision} />
              </Card>
            )}

            <CostLines
              itemId={decision.id}
              empty="The plan model has no cost lines for these options."
            />

            {options.length > 0 && (
              <DecisionTree
                decisionId={decision.id}
                title={decision.title}
                index={index}
              />
            )}

            <HistoryList recordId={decision.id} names={index.names} />
          </div>
        </>
      )}

      <ResponsiveDialog
        open={editing !== null}
        onClose={close}
        title={editing === "option" ? "Add an option" : "Change the decision"}
      >
        {decision && editing && (
          <ItemForm
            item={editing === "change" ? decision : null}
            type={editing === "option" ? "option" : undefined}
            parentId={editing === "option" ? decision.id : null}
            readerId={readerId}
            persons={persons}
            parties={tracker?.parties ?? []}
            options={options}
            onDone={close}
          />
        )}
      </ResponsiveDialog>
    </div>
  );
}

/** An option, its state, and the work it turns on. */
function OptionRow({
  option,
  fallback,
  index,
}: {
  option: WorkItemResponse;
  fallback: boolean;
  index: TrackerIndex;
}) {
  const work = index.descendants(option.id);
  return (
    <li className="space-y-1.5 py-2.5">
      <div className="flex items-start justify-between gap-3">
        <span className="flex items-center gap-1.5 font-medium text-foreground">
          {option.title}
          {fallback && <Pill>Fallback</Pill>}
        </span>
        <StatePill state={option.state} />
      </div>
      {work.length === 0 ? (
        <p className="text-xs text-muted-foreground">No work under it.</p>
      ) : (
        <ul aria-label={`Work for ${option.title}`} className="space-y-1">
          {work.map(({ item }) => (
            <li
              key={item.id}
              className="flex items-center justify-between gap-3 text-sm text-muted-foreground"
            >
              <span>{item.title}</span>
              <StatePill state={item.state} />
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}
