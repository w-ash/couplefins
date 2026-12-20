import { createContext, type ReactNode, useCallback, useContext } from "react";
import { undoChange, updateItem } from "@/api/generated/home/home";
import type { ActionOut, ItemStatus } from "@/api/generated/model";
import { useUndoableWrite } from "@/hooks/useUndoableWrite";
import { W } from "@/lib/home-words";

/** The keys of the actions that write a status at once. */
type StatusKey = "done" | "reopen" | "yes" | "no";

/** The toast's words for each write. */
const WORDS: Record<StatusKey, (title: string) => string> = {
  done: W["toast.done"],
  reopen: W["toast.reopened"],
  yes: (title) => W["toast.yes_no"](title, true),
  no: (title) => W["toast.yes_no"](title, false),
};

/** The history's why for each write; stored words, not shown here. */
const WHY: Record<StatusKey, string> = {
  done: "Marked done on the Home page",
  reopen: "Reopened on the Home page",
  yes: "Said yes on the Home page",
  no: "Said no on the Home page",
};

/** An action the read sends with the status it sets and the status it expects. */
export type StatusAction = ActionOut & {
  key: StatusKey;
  defaults: { status: ItemStatus };
  expect_status: ItemStatus;
};

/** Whether the action writes a status at once, rather than opening a dialog. */
export function isStatusAction(action: ActionOut): action is StatusAction {
  return (
    Object.hasOwn(WORDS, action.key) &&
    Boolean(action.defaults?.status) &&
    Boolean(action.expect_status)
  );
}

/** One status write: the action as sent, on the item `id`, titled `title`. */
type StatusChange = { action: StatusAction; id: string; title: string };

/** Sends the action's status; the change it answers is what its undo names. */
async function write({ action, id }: StatusChange) {
  const { change_id } = await updateItem(id, {
    changes: { status: action.defaults.status },
    expect: { status: action.expect_status },
    why: WHY[action.key],
  });
  return change_id ? { undo: () => undoChange(change_id) } : {};
}

const wordsOf = ({ action, title }: StatusChange) => WORDS[action.key](title);
const subjectOf = ({ title }: StatusChange) => title;
const recordOf = ({ id }: StatusChange) => id;

function useStatusWrite() {
  const { run, sending } = useUndoableWrite<StatusChange>({
    write,
    words: wordsOf,
    subject: subjectOf,
    record: recordOf,
  });
  /** Whether `action` on the item `id` is a write being sent. */
  const busy = useCallback(
    (id: string, action: ActionOut) =>
      sending.some((s) => s.id === id && s.action.key === action.key),
    [sending],
  );
  return { run, busy };
}

const RecordWrite = createContext<ReturnType<typeof useStatusWrite> | null>(
  null,
);

/**
 * Home's one status write, shared by the rows and the record's circle, actions and
 * options' answers: while one is sent for a record, no other is sent for it.
 */
export function RecordWriteProvider({ children }: { children: ReactNode }) {
  return <RecordWrite value={useStatusWrite()}>{children}</RecordWrite>;
}

export function useRecordWrite() {
  const write = useContext(RecordWrite);
  if (!write) throw new Error("useRecordWrite needs a RecordWriteProvider");
  return write;
}
