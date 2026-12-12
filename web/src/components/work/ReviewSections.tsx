import { type ReactNode, useState } from "react";
import type {
  AgentChangeResponse,
  ChangeResponse,
} from "@/api/generated/model";
import {
  useGetAgentChanges,
  useGetFirstView,
  useGetHeld,
  useSettleChange,
  useUndoChange,
} from "@/api/generated/work/work";
import { Banner } from "@/components/Banner";
import { Button } from "@/components/Button";
import { FormError } from "@/components/form";
import { Loaded, type QueryState } from "@/components/Page";
import { Section, SectionEmpty, SectionList } from "@/components/Section";
import { dotted, formatDateTime } from "@/lib/format";
import { useSaved } from "@/lib/query-keys";
import { changeAuthor, changeWords, valueText } from "@/lib/work";
import { type Answered, AnsweredNotice } from "./Answer";
import { WorkLine } from "./WorkLine";

/** One agent change: the record, what changed in words, its source, when, and why. */
function ChangeSummary({
  change,
  words,
  names,
}: {
  change: ChangeResponse;
  words: string | null;
  names: Map<string, string>;
}) {
  return (
    <div className="space-y-0.5">
      <p className="font-medium text-foreground">
        {names.get(change.record_id) ?? "A record"}
      </p>
      {words && <p className="text-sm text-foreground">{words}</p>}
      <p className="text-xs text-muted-foreground">
        {dotted(
          changeAuthor(change, names),
          change.source,
          formatDateTime(change.at),
        )}
      </p>
      <p className="text-xs text-muted-foreground">{change.why}</p>
    </div>
  );
}

function ReviewCard<T>({
  id,
  title,
  description,
  empty,
  query,
  label,
  children,
}: {
  id: string;
  title: string;
  description: string;
  empty: string;
  query: QueryState<T[]>;
  label: string;
  children: (rows: T[]) => ReactNode;
}) {
  return (
    <Section id={id} title={title} description={description}>
      <Loaded query={query} label={label} inline>
        {(changes) =>
          changes.length === 0 ? (
            <SectionEmpty>{empty}</SectionEmpty>
          ) : (
            <SectionList>{children(changes)}</SectionList>
          )
        }
      </Loaded>
    </Section>
  );
}

/** Agent changes held for the reader, each applied or refused. */
export function HeldChanges({ names }: { names: Map<string, string> }) {
  const query = useGetHeld();
  const settle = useSettleChange(useSaved("work"));
  return (
    <ReviewCard
      id="work-held"
      title="Held for you"
      description="Changes an agent asked for that wait on you."
      empty="Nothing is held for you."
      query={query}
      label="Loading held changes..."
    >
      {(held) => (
        <>
          {held.map((change) => {
            const stale =
              change.value_read !== null &&
              change.value_read !== change.old_value;
            return (
              <li key={change.id} className="space-y-2 py-3">
                <ChangeSummary
                  change={change}
                  words={changeWords(change, names)}
                  names={names}
                />
                {stale && (
                  <Banner
                    tone="warning"
                    role="status"
                    title="Changed since the agent read it"
                  >
                    <p>
                      The agent read{" "}
                      <strong>
                        {valueText(change.field, change.value_read, names)}
                      </strong>
                      ; it is now{" "}
                      <strong>
                        {valueText(change.field, change.old_value, names)}
                      </strong>
                      .
                    </p>
                  </Banner>
                )}
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    disabled={settle.isPending}
                    onClick={() =>
                      settle.mutate({
                        changeId: change.id,
                        data: { apply: true },
                      })
                    }
                  >
                    Apply
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={settle.isPending}
                    onClick={() =>
                      settle.mutate({
                        changeId: change.id,
                        data: { apply: false },
                      })
                    }
                  >
                    Refuse
                  </Button>
                </div>
              </li>
            );
          })}
          {settle.isError && (
            <li className="py-2">
              <FormError
                error={settle.error}
                fallback="Could not settle the change"
              />
            </li>
          )}
        </>
      )}
    </ReviewCard>
  );
}

/**
 * One agent write in words: "Added with" the fields an added item was made with (its
 * title is the line's name), or the fields the write changed.
 */
function writeWords(
  write: AgentChangeResponse,
  names: Map<string, string>,
): string {
  const fields = write.changes
    .filter((c) => !(write.made && c.field === "title"))
    .map((c) => changeWords(c, names))
    .filter((words) => words !== null);
  const words = dotted(...fields);
  if (!write.made) return words;
  return words ? `Added with ${words}` : "Added";
}

/**
 * Agent writes on the reader's items, each one change: Undo while nothing it set has
 * changed since, else both values.
 */
export function AgentChanges({ names }: { names: Map<string, string> }) {
  const query = useGetAgentChanges();
  const undo = useUndoChange(useSaved("work"));
  return (
    <ReviewCard
      id="work-agent-changes"
      title="Agent changes on your items"
      description="Applied at once. Undo takes one back; an item an agent added is dropped."
      empty="No agent has changed your items."
      query={query}
      label="Loading agent changes..."
    >
      {(writes) => (
        <>
          {writes.map((write) => (
            <li key={write.id} className="space-y-2 py-3">
              <ChangeSummary
                change={write.changes[0]}
                words={writeWords(write, names)}
                names={names}
              />
              {write.moved.length > 0 ? (
                <Banner tone="warning" role="status" title="Changed since">
                  {write.moved.map((m) => (
                    <p key={m.field}>
                      The agent set{" "}
                      <strong>
                        {valueText(m.field, m.agent_value, names)}
                      </strong>
                      ; it is now{" "}
                      <strong>
                        {valueText(m.field, m.current_value, names)}
                      </strong>
                      .
                    </p>
                  ))}
                </Banner>
              ) : (
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={undo.isPending}
                  onClick={() => undo.mutate({ changeId: write.id })}
                >
                  Undo
                </Button>
              )}
            </li>
          ))}
          {undo.isError && (
            <li className="py-2">
              <FormError
                error={undo.error}
                fallback="Could not undo the change"
              />
            </li>
          )}
        </>
      )}
    </ReviewCard>
  );
}

/** Proposed items for the reader, each answered Yes or No in one tap with an Undo. */
export function Proposals() {
  const query = useGetFirstView();
  const [answered, setAnswered] = useState<Answered | null>(null);
  return (
    <Section
      id="work-proposals"
      title="Proposed for you"
      description="New work an agent or a capture proposed. Yes opens it; No drops it."
    >
      <Loaded query={query} label="Loading proposals..." inline>
        {(view) => {
          const lines = view.needs_you.filter((line) => line.can_answer);
          return (
            <div className="space-y-3">
              {answered && (
                <AnsweredNotice
                  answered={answered}
                  onClose={() => setAnswered(null)}
                />
              )}
              {lines.length === 0 ? (
                <SectionEmpty>Nothing is proposed for you.</SectionEmpty>
              ) : (
                <SectionList>
                  {lines.map((line) => (
                    <WorkLine
                      key={line.id}
                      line={line}
                      onAnswered={setAnswered}
                    />
                  ))}
                </SectionList>
              )}
            </div>
          );
        }}
      </Loaded>
    </Section>
  );
}
