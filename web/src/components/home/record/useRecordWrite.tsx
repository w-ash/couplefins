import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useMemo,
} from "react";
import {
  reorderItem,
  setDate,
  undoChange,
  updateItem,
} from "@/api/generated/home/home";
import type {
  ActionOut,
  ItemFields,
  PickerOut,
  WriteOut,
  WriteResponse,
} from "@/api/generated/model";
import { useUndoableWrite } from "@/hooks/useUndoableWrite";
import { W } from "@/lib/home-words";

/** The keys of the actions that write at once. */
type WriteKey = "done" | "reopen" | "yes" | "no" | "chased";

/** The toast's words for each action's write. */
const WORDS: Record<WriteKey, (title: string) => string> = {
  done: W["toast.done"],
  reopen: W["toast.reopened"],
  yes: (title) => W["toast.yes_no"](title, true),
  no: (title) => W["toast.yes_no"](title, false),
  chased: W["toast.chased"],
};

/** The history's why for each write; stored words, not shown here. */
const WHY: Record<WriteKey, string> = {
  done: "Marked done on the Home page",
  reopen: "Reopened on the Home page",
  yes: "Said yes on the Home page",
  no: "Said no on the Home page",
  chased: "Chased today",
};
/** The history's why for a field changed with none asked. */
export const CHANGED_WHY = "Changed on the Home page";

/** An action the read sends with the values it writes. */
export type WriteAction = ActionOut & {
  key: WriteKey;
  defaults: Record<string, string | null>;
};

/** Whether the action writes at once, rather than opening a dialog. */
export function isWriteAction(action: ActionOut): action is WriteAction {
  return Object.hasOwn(WORDS, action.key) && Boolean(action.defaults);
}

/** A record as a write names it. */
export interface RecordRef {
  id: string;
  title: string;
}

/** What an editor answers for its picker. */
export interface Edit {
  value: string | null;
  /** The value the editor opened on. */
  from: string | null;
  /** The toast's words. */
  said: string;
  source?: string;
  why?: string;
  /** The answer to what the picker asks next (`next`). */
  next?: string | null;
}

/** One write to a record, and what it changes. */
interface Change extends RecordRef {
  field: string;
  /** The action pressed, whose button shows the write. */
  action?: ActionOut["key"];
  said: string;
  send: () => Promise<WriteResponse>;
}

/** What a picker's write changes, as a key. */
const fieldOf = (write: WriteOut) =>
  write.field ?? write.date_kind ?? write.route;

/** Sends an editor's answer by the write its picker names. */
function send(
  id: string,
  { write, next: asks }: PickerOut,
  { value, from, source = "", why = CHANGED_WHY, next }: Edit,
): Promise<WriteResponse> {
  if (write.route === "parent") {
    return reorderItem(id, {
      group: { kind: "step", parent_id: value ?? "" },
    });
  }
  if (write.route === "item_date" && write.date_kind) {
    return setDate(id, write.date_kind, { value, source, why, expect: from });
  }
  const field = write.field ?? "";
  const asked = next === undefined ? null : asks?.picker.write.field;
  return updateItem(id, {
    changes: {
      [field]: value,
      ...(value === null ? write.also_clear : write.also),
      ...(asked && { [asked]: next }),
    } as ItemFields,
    expect: { [field]: from },
    why,
  });
}

/** The change a write answers is what its undo names. */
async function write({ send }: Change) {
  const { change_id } = await send();
  return change_id ? { undo: () => undoChange(change_id) } : {};
}
const wordsOf = ({ said }: Change) => said;
const subjectOf = ({ title }: Change) => title;
const keyOf = ({ id, field }: Change) => `${id} ${field}`;

function useWrites() {
  const { run, sending } = useUndoableWrite<Change>({
    write,
    words: wordsOf,
    subject: subjectOf,
    key: keyOf,
  });
  /** Writes an action's values. */
  const act = useCallback(
    (action: WriteAction, { id, title }: RecordRef) =>
      run({
        id,
        title,
        field: Object.keys(action.defaults)[0],
        action: action.key,
        said: WORDS[action.key](title),
        send: () =>
          updateItem(id, {
            changes: action.defaults as ItemFields,
            expect: action.expect_status
              ? { status: action.expect_status }
              : undefined,
            why: WHY[action.key],
          }),
      }),
    [run],
  );
  /** Saves an editor's answer; answers whether it was saved. */
  const save = useCallback(
    ({ id, title }: RecordRef, picker: PickerOut, edit: Edit) =>
      run({
        id,
        title,
        field: fieldOf(picker.write),
        said: edit.said,
        send: () => send(id, picker, edit),
      }),
    [run],
  );
  return useMemo(
    () => ({
      act,
      save,
      /** Whether `action` on the item `id` is a write being sent. */
      busy: (id: string, action: ActionOut) =>
        sending.some((s) => s.id === id && s.action === action.key),
      /** Whether a write of what `picker` edits is being sent for the item `id`. */
      saving: (id: string, picker: PickerOut) =>
        sending.some((s) => s.id === id && s.field === fieldOf(picker.write)),
    }),
    [act, save, sending],
  );
}

const RecordWrite = createContext<ReturnType<typeof useWrites> | null>(null);

/**
 * Home's one write to a record: a field an editor saves, a status, and a chase, from a
 * row and from the record alike. While one is sent for a field, no other is sent for it.
 */
export function RecordWriteProvider({ children }: { children: ReactNode }) {
  return <RecordWrite value={useWrites()}>{children}</RecordWrite>;
}

export function useRecordWrite() {
  const write = useContext(RecordWrite);
  if (!write) throw new Error("useRecordWrite needs a RecordWriteProvider");
  return write;
}
