import { Signpost } from "lucide-react";
import { type Ref, useEffect, useId, useRef, useState } from "react";
import { useParams } from "react-router";
import type { WorkItemResponse } from "@/api/generated/model";
import { useGetHistory } from "@/api/generated/work/work";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { Dialog } from "@/components/Dialog";
import { Loaded, Page } from "@/components/Page";
import { Pill } from "@/components/Pill";
import { Section, SectionEmpty } from "@/components/Section";
import {
  AnswerButtons,
  type Answered,
  AnsweredNotice,
} from "@/components/work/Answer";
import { ChooseForm, SettleForm } from "@/components/work/DecisionForms";
import { DecisionTree } from "@/components/work/DecisionTree";
import { HeldNotes } from "@/components/work/HeldNotes";
import { HistoryList } from "@/components/work/HistoryList";
import { ItemForm } from "@/components/work/ItemForm";
import { MoreActions } from "@/components/work/MoreActions";
import { CostLines } from "@/components/work/PlanFigures";
import { StaleNote } from "@/components/work/StaleNote";
import { StatePill } from "@/components/work/StatePill";
import { useWorkData } from "@/hooks/useWorkData";
import { cn } from "@/lib/cn";
import { dotted, formatDate, formatShortDate } from "@/lib/format";
import { useIdentityStore } from "@/lib/identity";
import {
  deciderRule,
  deciderText,
  itemPath,
  settlement,
  type TrackerIndex,
  WORK_BACK,
} from "@/lib/work";

type Editing = "change" | "option" | "choose" | "confirm" | "reopen" | null;

const TITLES: Record<Exclude<Editing, null>, string> = {
  change: "Change the decision",
  option: "Add an option",
  choose: "Record a choice",
  confirm: "Confirm the choice",
  reopen: "Reopen the decision",
};

/**
 * A decision: the question and what is known first, then its options as cards to
 * choose from, and one action at a time: say yes or no to a proposal, record a choice,
 * or confirm the other's. A settled decision shows its outcome, who, and when; Reopen
 * and the edits wait in More.
 */
export function WorkDecisionPage() {
  const { id = "" } = useParams();
  const { index, persons, isLoading, error, refetch } = useWorkData();
  const history = useGetHistory(id);
  const me = useIdentityStore((s) => s.currentPersonId);
  const [editing, setEditing] = useState<Editing>(null);
  const [chosen, setChosen] = useState<string[]>([]);
  const [answered, setAnswered] = useState<Answered | null>(null);
  const close = () => setEditing(null);
  const outcome = useRef<HTMLDivElement>(null);
  const [confirmed, setConfirmed] = useState(false);
  // Confirm takes its own button away, so once its dialog closes, focus moves to the
  // outcome it settled.
  useEffect(() => {
    if (!confirmed || editing !== null) return;
    outcome.current?.focus();
    setConfirmed(false);
  }, [confirmed, editing]);
  const item = index.items.get(id);
  const decision = item?.type === "decision" ? item : undefined;
  const options = decision
    ? index.children(decision.id).filter((i) => i.type === "option")
    : [];
  const project = decision?.parent_id
    ? index.items.get(decision.parent_id)
    : undefined;
  const projectPath = project && itemPath(project);

  return (
    <Page
      width="4xl"
      icon={<Signpost className="size-6" />}
      title={decision?.title}
      back={
        project && projectPath
          ? { to: projectPath, label: project.title }
          : WORK_BACK
      }
    >
      <Loaded
        query={{ data: decision, isLoading, error, refetch }}
        label="Loading the decision..."
        notFound={{
          icon: <Signpost />,
          heading: "No such decision",
          description:
            "It may have been merged into another. Go back to Work to find it.",
        }}
      >
        {(decision) => {
          const choosing = ["open", "on_hold"].includes(decision.status);
          // A decided decision waits on the other's confirmation; only a final one is
          // past its decide-by and rule.
          const final = decision.status === "final";
          const settled = final || decision.status === "decided";
          const done = settlement(history.data, me);
          const one = decision.pick !== "any";
          const toggle = (optionId: string) =>
            setChosen((c) =>
              one
                ? [optionId]
                : c.includes(optionId)
                  ? c.filter((x) => x !== optionId)
                  : [...c, optionId],
            );
          return (
            <div className="space-y-4 sm:space-y-6">
              {answered && (
                <AnsweredNotice
                  answered={answered}
                  onClose={() => setAnswered(null)}
                />
              )}
              <Card className="space-y-4">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <StatePill state={decision.state} />
                  <p className="text-sm text-muted-foreground">
                    {dotted(
                      !final &&
                        decision.decide_by &&
                        `Decide by ${formatDate(decision.decide_by)}`,
                      !final && deciderRule(decision, index.names),
                      decision.owner_person_id &&
                        `Owner ${index.names.get(decision.owner_person_id)}`,
                    )}
                  </p>
                </div>
                {settled && (
                  <Outcome
                    ref={outcome}
                    decision={decision}
                    options={options}
                    decider={deciderText(decision, history.data, index.names)}
                    at={done.at}
                    waiting={
                      final
                        ? null
                        : {
                            chooser: done.byMe
                              ? "You"
                              : done.chooser &&
                                (index.names.get(done.chooser) ?? null),
                            on: done.byMe
                              ? (persons.find((p) => p.id !== me)?.name ??
                                "the other")
                              : "you",
                          }
                    }
                  />
                )}
                {decision.notes && (
                  <div className="space-y-1">
                    <h2 className="text-sm font-medium text-foreground">
                      What we know
                    </h2>
                    <p className="whitespace-pre-line text-sm text-foreground">
                      {decision.notes}
                    </p>
                  </div>
                )}
                <StaleNote text={decision.flag} />
                <HeldNotes held={decision.held} names={index.names} />
                <div className="flex flex-wrap items-start justify-between gap-2">
                  {decision.status === "proposed" ? (
                    <AnswerButtons item={decision} onAnswered={setAnswered} />
                  ) : choosing ? (
                    <Button
                      disabled={options.length > 0 && chosen.length === 0}
                      onClick={() => setEditing("choose")}
                    >
                      Record a choice
                    </Button>
                  ) : decision.status === "decided" &&
                    history.data &&
                    !done.byMe ? (
                    <Button onClick={() => setEditing("confirm")}>
                      Confirm
                    </Button>
                  ) : (
                    <span />
                  )}
                  <MoreActions
                    label={`More for ${decision.title}`}
                    actions={[
                      {
                        label: "Change the decision",
                        onSelect: () => setEditing("change"),
                      },
                      {
                        label: "Add an option",
                        onSelect: () => setEditing("option"),
                      },
                      ...(settled
                        ? [
                            {
                              label: "Reopen",
                              onSelect: () => setEditing("reopen"),
                            },
                          ]
                        : []),
                    ]}
                  />
                </div>
                {choosing && options.length > 0 && chosen.length === 0 && (
                  <p className="text-xs text-muted-foreground">
                    Pick {one ? "an option" : "one or more options"} below to
                    record a choice.
                  </p>
                )}
              </Card>

              <Section
                id="work-options"
                title={
                  choosing ? (one ? "Choose one" : "Choose any") : "Options"
                }
              >
                {options.length === 0 ? (
                  <SectionEmpty>
                    {choosing
                      ? "No options yet. Add one from More, or record the outcome in words."
                      : "No options recorded."}
                  </SectionEmpty>
                ) : (
                  <ul className="space-y-2">
                    {options.map((option) => (
                      <OptionCard
                        key={option.id}
                        option={option}
                        fallback={option.id === decision.fallback_option_id}
                        index={index}
                        pick={
                          choosing
                            ? {
                                type: one ? "radio" : "checkbox",
                                name: `choose-${decision.id}`,
                                checked: chosen.includes(option.id),
                                onChange: () => toggle(option.id),
                              }
                            : null
                        }
                        onAnswered={setAnswered}
                      />
                    ))}
                  </ul>
                )}
              </Section>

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
          );
        }}
      </Loaded>

      <Dialog
        open={editing !== null}
        onClose={close}
        title={editing ? TITLES[editing] : ""}
      >
        {decision && (editing === "change" || editing === "option") && (
          <ItemForm
            item={editing === "change" ? decision : null}
            type={editing === "option" ? "option" : undefined}
            parentId={editing === "option" ? decision.id : null}
            options={options}
            onDone={close}
          />
        )}
        {decision && editing === "choose" && (
          <ChooseForm
            decision={decision}
            options={options}
            chosen={chosen}
            onDone={() => {
              setChosen([]);
              close();
            }}
          />
        )}
        {decision && (editing === "confirm" || editing === "reopen") && (
          <SettleForm
            decision={decision}
            action={editing}
            onSaved={() => setConfirmed(editing === "confirm")}
            onDone={close}
          />
        )}
      </Dialog>
    </Page>
  );
}

/**
 * A settled decision's outcome: what was chosen, who decided, and when. A decided one
 * says who chose and whose confirmation it waits on.
 */
function Outcome({
  ref,
  decision,
  options,
  decider,
  at,
  waiting,
}: {
  ref: Ref<HTMLDivElement>;
  decision: WorkItemResponse;
  options: WorkItemResponse[];
  decider: string | null;
  at: string | null;
  waiting: { chooser: string | null; on: string } | null;
}) {
  const chose = options
    .filter((o) => o.status === "decided")
    .map((o) => o.title)
    .join(", ");
  const chooser = waiting?.chooser;
  return (
    <div
      ref={ref}
      tabIndex={-1}
      className="space-y-1 rounded-md outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      {chose && (
        <p className="text-base font-medium text-foreground">
          {chooser ? `${chooser} chose` : "Chose"} {chose}
        </p>
      )}
      {decision.outcome && (
        <p className="text-sm text-foreground">{decision.outcome}</p>
      )}
      <p className="text-sm text-muted-foreground">
        {dotted(
          chooser ? !chose && `${chooser} chose` : decider,
          at && formatShortDate(at),
        )}
      </p>
      {waiting && (
        <p className="text-sm text-muted-foreground">
          Waits on {waiting.on} to confirm.
        </p>
      )}
    </div>
  );
}
interface Pick {
  type: "radio" | "checkbox";
  name: string;
  checked: boolean;
  onChange: () => void;
}

/** An option as a card: picked while the decision is open, with the work it turns on. */
function OptionCard({
  option,
  fallback,
  index,
  pick,
  onAnswered,
}: {
  option: WorkItemResponse;
  fallback: boolean;
  index: TrackerIndex;
  pick: Pick | null;
  onAnswered: (answered: Answered) => void;
}) {
  const work = index.descendants(option.id);
  const Body = pick ? "label" : "div";
  const titleId = useId();
  return (
    <li className="space-y-2">
      <Body
        className={cn(
          "block space-y-2 rounded-lg border border-border-muted px-3 py-2.5 transition-colors",
          pick &&
            "cursor-pointer has-[:checked]:border-primary/40 has-[:checked]:bg-primary/5",
        )}
      >
        <div className="flex items-start justify-between gap-3">
          <span className="flex min-h-6 items-center gap-2.5 font-medium text-foreground">
            {pick && (
              <input
                type={pick.type}
                name={pick.name}
                checked={pick.checked}
                onChange={pick.onChange}
                aria-labelledby={titleId}
                className="size-4 shrink-0"
              />
            )}
            <span id={titleId}>{option.title}</span>
            {fallback && <Pill>Fallback</Pill>}
          </span>
          {(!pick || option.status === "proposed") && (
            <StatePill state={option.state} />
          )}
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
      </Body>
      <HeldNotes held={option.held} names={index.names} />
      {option.status === "proposed" && (
        <AnswerButtons item={option} onAnswered={onAnswered} />
      )}
    </li>
  );
}
