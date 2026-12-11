import { type ReactNode, useState } from "react";
import type { ChangeResponse, UndoResponse } from "@/api/generated/model";
import {
  useGetAgentChanges,
  useGetHeld,
  useSettleChange,
  useUndoChange,
} from "@/api/generated/work/work";
import { Banner } from "@/components/Banner";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { Loaded, type QueryState } from "@/components/Page";
import { SectionHeader } from "@/components/SectionHeader";
import { dotted, formatShortDate } from "@/lib/format";
import { useInvalidate, useSaved } from "@/lib/query-keys";
import { changeAuthor, changeWords, valueText } from "@/lib/work";
import { RefusalError } from "./fields";

/** One agent change: the record, the change in words, its source, when, and why. */
function ChangeSummary({
  change,
  names,
}: {
  change: ChangeResponse;
  names: Map<string, string>;
}) {
  const words = changeWords(change, names);
  return (
    <div className="space-y-0.5">
      <p className="font-medium text-foreground">
        {names.get(change.record_id) ?? "A record"}
      </p>
      <p className="text-sm text-foreground">{words ?? "Made this item"}</p>
      <p className="text-xs text-muted-foreground">
        {dotted(
          changeAuthor(change, names),
          change.source,
          formatShortDate(change.at),
        )}
      </p>
      <p className="text-xs text-muted-foreground">{change.why}</p>
    </div>
  );
}

function ReviewCard({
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
  query: QueryState<ChangeResponse[]>;
  label: string;
  children: (changes: ChangeResponse[]) => ReactNode;
}) {
  return (
    <Card as="section" aria-labelledby={id}>
      <SectionHeader id={id} title={title} />
      <p className="mt-0.5 text-xs text-muted-foreground">{description}</p>
      <Loaded query={query} label={label} inline>
        {(changes) =>
          changes.length === 0 ? (
            <p className="mt-3 text-sm text-muted-foreground">{empty}</p>
          ) : (
            <ul className="mt-2 divide-y divide-border-muted">
              {children(changes)}
            </ul>
          )
        }
      </Loaded>
    </Card>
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
                <ChangeSummary change={change} names={names} />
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
              <RefusalError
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

/** Agent changes on the reader's items, each with an Undo. */
export function AgentChanges({ names }: { names: Map<string, string> }) {
  const invalidate = useInvalidate("work");
  const query = useGetAgentChanges();
  const [kept, setKept] = useState<Record<string, UndoResponse>>({});
  const undo = useUndoChange({
    mutation: {
      onSuccess: (res, { changeId }) => {
        if (!res.undone) setKept((k) => ({ ...k, [changeId]: res }));
        invalidate();
      },
    },
  });
  return (
    <ReviewCard
      id="work-agent-changes"
      title="Agent changes on your items"
      description="Applied at once; undo any of them."
      empty="No agent has changed your items."
      query={query}
      label="Loading agent changes..."
    >
      {(changes) => (
        <>
          {changes.map((change) => {
            const result = kept[change.id];
            return (
              <li key={change.id} className="space-y-2 py-3">
                <ChangeSummary change={change} names={names} />
                {result ? (
                  <Banner
                    tone="warning"
                    role="status"
                    title="Not undone: changed since"
                  >
                    <p>
                      The agent set{" "}
                      <strong>
                        {valueText(change.field, result.agent_value, names)}
                      </strong>
                      ; it is now{" "}
                      <strong>
                        {valueText(change.field, result.current_value, names)}
                      </strong>
                      .
                    </p>
                  </Banner>
                ) : (
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={undo.isPending}
                    onClick={() => undo.mutate({ changeId: change.id })}
                  >
                    Undo
                  </Button>
                )}
              </li>
            );
          })}
          {undo.isError && (
            <li className="py-2">
              <RefusalError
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
