import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useMemo,
  useRef,
} from "react";
import {
  createItem,
  createParty,
  createPlace,
  reorderItem,
  setDate,
  undoChange,
  updateItem,
  updateParty,
  updatePlace,
} from "@/api/generated/home/home";
import type {
  ActionOut,
  AddOut,
  ItemFields,
  PartyFields,
  PartyKind,
  PickerOut,
  PlaceFields,
  WriteOut,
  WriteResponse,
} from "@/api/generated/model";
import { useUndoableWrite } from "@/hooks/useUndoableWrite";
import { W } from "@/lib/home-words";
import { useIdentityStore } from "@/lib/identity";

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
const CHANGED_WHY = "Changed on the Home page";
/** The history's why for a record added. */
const ADDED_WHY = "Added on the Home page";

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
  /** Whether it adds the record, which is said though nothing undoes it. */
  adds?: boolean;
  send: () => Promise<WriteResponse>;
}

/** What a picker's write changes, as a key. */
const fieldOf = (write: WriteOut) =>
  write.field ?? write.date_kind ?? write.route;

/** Sends an editor's answer by the write its picker names. */
function send(
  id: string,
  { write, separator, next: asks }: PickerOut,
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
  const changes = {
    [field]: separator && value !== null ? namesIn(value, separator) : value,
    ...(value === null ? write.also_clear : write.also),
    ...(asked && { [asked]: next }),
  };
  if (write.route === "party") {
    return updateParty(id, { changes: changes as PartyFields, why });
  }
  if (write.route === "place") {
    return updatePlace(id, { changes: changes as PlaceFields, why });
  }
  return updateItem(id, {
    changes: changes as ItemFields,
    expect: { [field]: from },
    why,
  });
}

/** The names of a text that lists them. */
const namesIn = (text: string, separator: string) =>
  text
    .split(separator)
    .map((name) => name.trim())
    .filter(Boolean);

/** Makes the record an Add names: its values, and the answer to what it asks. */
function createRecord(
  { type, defaults, ask }: AddOut,
  name: string,
  asked: string | null,
): Promise<WriteResponse> {
  const values = { ...defaults, ...(ask && { [ask.field]: asked }) };
  const why = ADDED_WHY;
  if (type === "party") {
    const { kind, ...fields } = values;
    return createParty({ name, kind: kind as PartyKind, fields, why });
  }
  if (type === "place") return createPlace({ name, fields: values, why });
  const { parent_id, ...fields } = values;
  return createItem({
    type,
    title: name,
    parent_id,
    fields: fields as ItemFields,
    why,
  });
}

/** The id of the person logged in. */
const person = () => useIdentityStore.getState().currentPersonId;

/** The change a write answers is what its undo names; with none, it changed nothing. */
async function write({ send, adds, said }: Change) {
  const { change_id } = await send();
  if (change_id) return { undo: () => undoChange(change_id) };
  return adds ? { words: said } : {};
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
  /** Saves an editor's answer. */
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
  const adds = useRef<{ count: number; last: Promise<unknown> }>({
    count: 0,
    last: Promise.resolve(),
  });
  /**
   * Makes the record `add` names, with the answer to what it asks, and answers its id.
   * Several may be on their way: each is sent once the one before it has its answer, so
   * they are made in the order given. `heard` is as `useUndoableWrite`'s. Once another
   * person, or none, is logged in, what waits is not sent, and no refusal is answered.
   */
  const create = useCallback(
    async (
      add: AddOut,
      name: string,
      asked: string | null = null,
      heard?: (error: unknown) => boolean,
    ) => {
      adds.current.count += 1;
      const by = person();
      const left = () => person() !== by;
      let id: string | undefined;
      const { error } = await run(
        {
          id: `add ${adds.current.count}`,
          title: name,
          field: "add",
          said: W["toast.added"](name),
          adds: true,
          send: async () => {
            const made = adds.current.last.then(() => {
              if (left()) throw new Error("Not sent: its person logged out");
              return createRecord(add, name, asked);
            });
            adds.current.last = made.catch(() => {});
            const answer = await made;
            id = answer.id;
            return answer;
          },
        },
        (refusal) => left() || !!heard?.(refusal),
      );
      return left() ? {} : { id, error };
    },
    [run],
  );
  return useMemo(
    () => ({
      act,
      save,
      create,
      /** Whether `action` on the item `id` is a write being sent. */
      busy: (id: string, action: ActionOut) =>
        sending.some((s) => s.id === id && s.action === action.key),
      /** Whether a write of what `picker` edits is being sent for the item `id`. */
      saving: (id: string, picker: PickerOut) =>
        sending.some((s) => s.id === id && s.field === fieldOf(picker.write)),
    }),
    [act, save, create, sending],
  );
}

const RecordWrite = createContext<ReturnType<typeof useWrites> | null>(null);

/**
 * Home's one write to a record: a field an editor saves, a status, a chase, and an Add,
 * from a row and from the record alike. While one is sent for a field, no other is sent
 * for it; Adds wait their turn.
 */
export function RecordWriteProvider({ children }: { children: ReactNode }) {
  return <RecordWrite value={useWrites()}>{children}</RecordWrite>;
}

export function useRecordWrite() {
  const write = useContext(RecordWrite);
  if (!write) throw new Error("useRecordWrite needs a RecordWriteProvider");
  return write;
}
