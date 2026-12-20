import { useCallback, useRef, useState } from "react";
import { ApiError, errorText } from "@/api/client";
import { type Undo, useBeginWrite } from "@/components/UndoToast";
import { W } from "@/lib/home-words";
import { useInvalidate } from "@/lib/query-keys";

/**
 * What a write answers: the way to undo it. `words`, the write's own result, shows
 * with no Undo; an answer with neither changed nothing.
 */
export type Undoable = {
  undo?: () => Promise<{ undone: boolean }>;
  words?: string;
};

/** An undo's result in words: undone, changed since, or the error thrown on. */
export async function undoWords(
  undo: () => Promise<{ undone: boolean }>,
  subject: string,
): ReturnType<Undo> {
  const kept = { undone: false, words: W["toast.changed_since"](subject) };
  try {
    const { undone } = await undo();
    return undone ? { undone, words: W["toast.undone"](subject) } : kept;
  } catch (error) {
    if (error instanceof ApiError && error.status === 409) return kept;
    throw error;
  }
}

/**
 * The one way Home writes: send the write while the control shows it pending, refetch
 * Home's reads (the old content stays until the new arrives), then show the toast with
 * Undo, so the toast and the new content show together. Undo does the same through the
 * write's `undo`. A write that begins closes the toast of the one before. A refused write
 * shows the server's words with no Undo. A second run for a key while one is sent for it
 * does nothing; a run for another key is sent. `run` answers whether its write was saved.
 * `sending` holds the values being sent or undone, each until its refetch lands.
 */
export function useUndoableWrite<V>({
  write,
  words,
  subject,
  key,
}: {
  write: (v: V) => Promise<Undoable>;
  /** The toast's words for a saved write. */
  words: (v: V) => string;
  /** The subject of the undo's and refusal's words: the record's title. */
  subject: (v: V) => string;
  /** What the write changes: a record, or one field of it. */
  key: (v: V) => string;
}): { run: (v: V) => Promise<boolean>; sending: V[] } {
  const begin = useBeginWrite();
  const invalidate = useInvalidate("home");
  const busy = useRef(new Set<string>());
  const [sending, setSending] = useState<V[]>([]);

  const run = useCallback(
    async (v: V) => {
      const id = key(v);
      if (busy.current.has(id)) return false;
      busy.current.add(id);
      const toast = begin();
      let saved = false;
      /** Runs `work` with `v` among the values being sent. */
      const sent = async <T>(work: () => Promise<T>): Promise<T> => {
        setSending((all) => [...all, v]);
        try {
          return await work();
        } finally {
          setSending((all) => all.filter((other) => other !== v));
        }
      };
      await sent(async () => {
        try {
          const { undo, words: said } = await write(v);
          saved = true;
          await invalidate();
          if (said) {
            toast(said);
            return;
          }
          if (!undo) return;
          const about = subject(v);
          toast(
            words(v),
            () =>
              sent(async () => {
                try {
                  return await undoWords(undo, about);
                } finally {
                  await invalidate();
                }
              }),
            about,
          );
        } catch (error) {
          await invalidate();
          toast(W["toast.refused"](subject(v), errorText(error, "") || null));
        } finally {
          busy.current.delete(id);
        }
      });
      return saved;
    },
    [begin, invalidate, key, subject, words, write],
  );

  return { run, sending };
}
