import { useEffect, useRef } from "react";
import { useUndoDone } from "@/api/generated/work/work";
import { Button } from "@/components/Button";
import { FormError } from "@/components/form";
import { useSaved } from "@/lib/query-keys";
import type { Doable } from "./DoneButton";

/**
 * What a one-tap change did, with an Undo until it is undone, and a Close. The tap
 * takes its own control away, and so does Undo, so focus moves to Undo while it can
 * run, then to Close.
 */
export function UndoNotice({
  message,
  undo,
  onClose,
}: {
  message: string;
  /** Left out once the change is undone. */
  undo?: {
    run: () => void;
    pending: boolean;
    error: unknown;
    fallback: string;
  };
  onClose: () => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const first = undo ? "undo" : "close";
  useEffect(() => {
    box.current
      ?.querySelector<HTMLButtonElement>(`[data-action="${first}"]`)
      ?.focus();
  }, [first]);
  return (
    <div
      ref={box}
      role="status"
      className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-lg border border-border bg-card px-4 py-2 text-sm"
    >
      <span className="text-foreground">{message}</span>
      <span className="flex items-center gap-1">
        {undo && (
          <Button
            variant="quiet"
            tone="primary"
            loading={undo.pending}
            onClick={undo.run}
            data-action="undo"
          >
            Undo
          </Button>
        )}
        <Button variant="quiet" onClick={onClose} data-action="close">
          Close
        </Button>
      </span>
      {undo && <FormError error={undo.error} fallback={undo.fallback} />}
    </div>
  );
}

/** The task just marked done, with an Undo: the status comes back unless it moved since. */
export function UndoDone({
  item,
  onClose,
}: {
  item: Doable;
  onClose: () => void;
}) {
  const undo = useUndoDone(useSaved("work"));
  const state = undo.data?.state;
  return (
    <UndoNotice
      message={
        state === "applied"
          ? `${item.title} is open again.`
          : state === "held"
            ? `${item.title} changed since; your undo waits on the review page.`
            : `Marked done: ${item.title}.`
      }
      undo={
        state
          ? undefined
          : {
              run: () => undo.mutate({ itemId: item.id }),
              pending: undo.isPending,
              error: undo.error,
              fallback: "Could not undo it",
            }
      }
      onClose={onClose}
    />
  );
}
