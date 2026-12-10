import { useState } from "react";
import type { ChangeResponse, UndoResponse } from "@/api/generated/model";
import {
  useGetAgentChanges,
  useGetHeld,
  useSettleChange,
  useUndoChange,
} from "@/api/generated/work/work";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { InlineError } from "@/components/InlineError";
import { WarningBanner } from "@/components/WarningBanner";
import { formatShortDate } from "@/lib/format";
import {
  changeAuthor,
  changeWords,
  refusalText,
  useInvalidateWork,
  valueText,
} from "@/lib/work";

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
      <p className="text-sm text-foreground">
        {words ? words.text : "Made this item"}
      </p>
      <p className="text-xs text-muted-foreground">
        {[
          changeAuthor(change, names),
          change.source,
          formatShortDate(change.at),
        ]
          .filter(Boolean)
          .join(" · ")}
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
  count,
  children,
}: {
  id: string;
  title: string;
  description: string;
  empty: string;
  count: number;
  children: React.ReactNode;
}) {
  return (
    <Card as="section" aria-labelledby={id}>
      <h2 id={id} className="font-medium text-foreground">
        {title}
      </h2>
      <p className="mt-0.5 text-xs text-muted-foreground">{description}</p>
      {count === 0 ? (
        <p className="mt-3 text-sm text-muted-foreground">{empty}</p>
      ) : (
        <ul className="mt-2 divide-y divide-border-muted">{children}</ul>
      )}
    </Card>
  );
}

/** Agent changes held for the reader, each applied or refused. */
export function HeldChanges({ names }: { names: Map<string, string> }) {
  const invalidate = useInvalidateWork();
  const { data } = useGetHeld();
  const held = data?.status === 200 ? data.data : [];
  const settle = useSettleChange({ mutation: { onSuccess: invalidate } });
  return (
    <ReviewCard
      id="work-held"
      title="Held for you"
      description="Changes an agent asked for that wait on you."
      empty="Nothing is held for you."
      count={held.length}
    >
      {held.map((change) => {
        const stale =
          change.value_read !== null && change.value_read !== change.old_value;
        return (
          <li key={change.id} className="space-y-2 py-3">
            <ChangeSummary change={change} names={names} />
            {stale && (
              <WarningBanner
                role="status"
                title="Changed since the agent read it"
              >
                <p className="text-sm text-warning-muted-foreground">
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
              </WarningBanner>
            )}
            <div className="flex gap-2">
              <Button
                size="sm"
                disabled={settle.isPending}
                onClick={() =>
                  settle.mutate({ changeId: change.id, data: { apply: true } })
                }
              >
                Apply
              </Button>
              <Button
                size="sm"
                variant="secondary"
                disabled={settle.isPending}
                onClick={() =>
                  settle.mutate({ changeId: change.id, data: { apply: false } })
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
          <InlineError>
            {refusalText(settle.error, "Could not settle the change")}
          </InlineError>
        </li>
      )}
    </ReviewCard>
  );
}

/** Agent changes on the reader's items, each with an Undo. */
export function AgentChanges({ names }: { names: Map<string, string> }) {
  const invalidate = useInvalidateWork();
  const { data } = useGetAgentChanges();
  const changes = data?.status === 200 ? data.data : [];
  const [kept, setKept] = useState<Record<string, UndoResponse>>({});
  const undo = useUndoChange({
    mutation: {
      onSuccess: (res, { changeId }) => {
        if (res.status === 200 && !res.data.undone) {
          setKept((k) => ({ ...k, [changeId]: res.data }));
        }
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
      count={changes.length}
    >
      {changes.map((change) => {
        const result = kept[change.id];
        return (
          <li key={change.id} className="space-y-2 py-3">
            <ChangeSummary change={change} names={names} />
            {result ? (
              <WarningBanner role="status" title="Not undone: changed since">
                <p className="text-sm text-warning-muted-foreground">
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
              </WarningBanner>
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
          <InlineError>
            {refusalText(undo.error, "Could not undo the change")}
          </InlineError>
        </li>
      )}
    </ReviewCard>
  );
}
