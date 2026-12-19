import { useCallback, useRef, useState } from "react";
import { ApiError, errorText } from "@/api/client";
import { undoChange } from "@/api/generated/home/home";
import { useUndoToast } from "@/components/UndoToast";
import { W } from "@/lib/home-words";
import { useInvalidate } from "@/lib/query-keys";

/**
 * What a write answers: the change it made, or the way to undo it. The `undo` form
 * serves today's reverse routes. `words`, the write's own result, shows with no Undo;
 * an answer with none of them changed nothing.
 */
export type Undoable = {
  change_id?: string | null;
  undo?: () => Promise<{ undone: boolean }>;
  words?: string;
};

/** The words of an undo's result: undone, changed since, or the error thrown on. */
export async function undoWords(
  undo: () => Promise<{ undone: boolean }>,
  subject: string,
): Promise<string> {
  try {
    const { undone } = await undo();
    return W[undone ? "toast.undone" : "toast.changed_since"](subject);
  } catch (error) {
    if (error instanceof ApiError && error.status === 409) {
      return W["toast.changed_since"](subject);
    }
    throw error;
  }
}

/**
 * The one way Home writes: send the write while the control shows it pending, refetch
 * Home's reads (the old content stays until the new arrives), then show the toast with
 * Undo, so the toast and the new content show together. Undo does the same through the
 * undo route. A refused write shows the server's words with no Undo. A second run while
 * one is sent does nothing. `sending` is the value being sent, until its refetch lands.
 */
export function useUndoableWrite<V>({
  write,
  words,
  subject,
  onRefused,
}: {
  write: (v: V) => Promise<Undoable>;
  /** The toast's words for a saved write. */
  words: (v: V) => string;
  /** The subject of the undo's and refusal's words: the record's title. */
  subject: (v: V) => string;
  /** The caller's own state after a refusal. */
  onRefused?: (v: V, error: unknown) => void;
}): { run: (v: V) => Promise<void>; sending: V | null } {
  const toast = useUndoToast();
  const invalidate = useInvalidate("home");
  const busy = useRef(false);
  const [sending, setSending] = useState<V | null>(null);

  const run = useCallback(
    async (v: V) => {
      if (busy.current) return;
      busy.current = true;
      setSending(() => v);
      try {
        const reply = await write(v);
        await invalidate();
        const { change_id: changeId, undo: reverse, words: said } = reply;
        if (said) {
          toast(said);
          return;
        }
        const undo =
          reverse ?? (changeId ? () => undoChange(changeId) : undefined);
        if (!undo) return;
        const about = subject(v);
        toast(
          words(v),
          async () => {
            try {
              return await undoWords(undo, about);
            } finally {
              await invalidate();
            }
          },
          about,
        );
      } catch (error) {
        await invalidate();
        toast(W["toast.refused"](subject(v), errorText(error, "") || null));
        onRefused?.(v, error);
      } finally {
        busy.current = false;
        setSending(null);
      }
    },
    [invalidate, onRefused, subject, toast, words, write],
  );

  return { run, sending };
}
