import {
  createContext,
  type ReactNode,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import { useLocation } from "react-router";
import type { AddOut } from "@/api/generated/model";
import { Dialog, DialogForm } from "@/components/Dialog";
import { FormError, Select, TextField } from "@/components/form";
import { useHomePickers } from "@/hooks/useHomePickers";
import { W } from "@/lib/home-words";
import { Choices } from "./CaptureForms";
import { useRecordWrite } from "./record/useRecordWrite";

/** Brings the row `el` is in into view, where its scroller keeps it clear of the toast. */
export const showRow = (el: Element | null | undefined) =>
  el?.closest("li, tr")?.scrollIntoView({ block: "nearest" });

/**
 * Adds a record by its name, with what the Add asks beside it. Enter or Add goes to the
 * first empty part, else sends it. A refusal shows here, on a line always kept for it, or
 * in the toast once the form is closed.
 */
function AddForm({
  add,
  onDone,
  onCancel,
}: {
  add: AddOut;
  /** Takes the new record's id. */
  onDone: (id: string) => void;
  onCancel: () => void;
}) {
  const { ask } = add;
  const write = useRecordWrite();
  const pickers = useHomePickers();
  const [name, setName] = useState("");
  const [asked, setAsked] = useState("");
  const [sending, setSending] = useState(false);
  const [refusal, setRefusal] = useState<unknown>(null);
  const parts = useRef<HTMLDivElement>(null);
  const open = useRef(false);
  useEffect(() => {
    open.current = true;
    return () => {
      open.current = false;
    };
  }, []);

  const save = async () => {
    const fields = parts.current?.querySelectorAll<
      HTMLInputElement | HTMLSelectElement
    >("input, select");
    const empty = [...(fields ?? [])].find((el) => !el.value.trim());
    if (empty) return empty.focus();
    setRefusal(null);
    setSending(true);
    const { id } = await write.create(add, name.trim(), asked, (error) => {
      if (open.current) setRefusal(error);
      return open.current;
    });
    if (!open.current) return;
    setSending(false);
    if (id) onDone(id);
  };
  return (
    <DialogForm
      onSubmit={() => void save()}
      mutation={{ isPending: sending, error: null }}
      submitLabel={W["dialog.add"]}
      onCancel={onCancel}
    >
      <div ref={parts} className="space-y-4">
        <TextField label={add.name_label} value={name} onChange={setName} />
        {ask && (
          <Select label={ask.label} value={asked} onChange={setAsked}>
            <option value="">{W["form.choose"]}</option>
            <Choices
              choices={[
                ...(ask.choices ?? []),
                ...((ask.pickers_key && pickers.data?.[ask.pickers_key]) || []),
              ]}
            />
          </Select>
        )}
      </div>
      <div className="min-h-5">
        <FormError
          error={refusal ?? pickers.error}
          fallback={W["dialog.error"]}
        />
      </div>
    </DialogForm>
  );
}

const Adds = createContext<{
  ask?: (add: AddOut) => void;
  at?: string;
}>({});

/**
 * Holds the dialog of the Adds in `children`, so one stays open when the group or the
 * empty list it was opened from goes, and brings the row it adds into view. `at` names
 * the place of the Adds, where the page has the same ones elsewhere.
 */
export function AddDialog({
  at,
  children,
}: {
  at?: string;
  children: ReactNode;
}) {
  const [add, setAdd] = useState<AddOut | null>(null);
  const [adds] = useState(() => ({ ask: setAdd, at }));
  const box = useRef<HTMLDivElement>(null);
  const close = () => setAdd(null);
  return (
    <Adds value={adds}>
      <div ref={box} className="contents">
        {children}
      </div>
      <Dialog open={add !== null} onClose={close} title={add?.label ?? ""}>
        {add && (
          <AddForm
            add={add}
            onCancel={close}
            onDone={(id) => {
              close();
              showRow(
                box.current?.querySelector(`[data-row-id="${CSS.escape(id)}"]`),
              );
            }}
          />
        )}
      </Dialog>
    </Adds>
  );
}

/** Opens the dialog of an Add. */
export function useAskAdd() {
  const { ask } = useContext(Adds);
  if (!ask) throw new Error("useAskAdd needs an AddDialog");
  return ask;
}

/** The place of the Adds here: the part of the page `AddDialog` names, else the page. */
export function useAddPlace() {
  const { pathname } = useLocation();
  return useContext(Adds).at ?? pathname;
}
