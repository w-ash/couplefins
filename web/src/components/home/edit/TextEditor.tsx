import {
  type KeyboardEvent,
  type ReactNode,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { flushSync } from "react-dom";
import type { PickerOut } from "@/api/generated/model";
import { useRunUndo } from "@/components/UndoToast";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import { type RecordRef, useRecordWrite } from "../record/useRecordWrite";

/** A text being edited: what it opened on, what is typed, and a text the server refused. */
interface Draft {
  from: string;
  text: string;
  refused?: string;
}

/** The height the field's text takes, whatever the field's own. */
function textHeight(el: HTMLTextAreaElement): number {
  const { height } = el.style;
  el.style.height = "0";
  const needed = el.scrollHeight;
  el.style.height = height;
  return needed;
}

/**
 * A text edited where it is read. Its words stay and hold the box, with a field of the
 * same box and type over them: clear at rest, and in the words' place once it has focus.
 * So nothing moves as it opens; only typing more lines makes the box grow. Enter, Tab or
 * leaving saves; Escape brings the saved text back. A refused text stays, ringed, till
 * it saves or Escape. Notes (`multiline`) take new lines, and Cmd+Enter or Ctrl+Enter
 * saves them. Cmd+Z or Ctrl+Z takes back what is typed, and with nothing typed runs the
 * toast's Undo. A field that goes away with its page saves as one left.
 *
 * `children` are the words. Words drawn otherwise than the field draws its text are
 * given as a function: they take the press, and open the field at a place in the text.
 */
export function TextEditor({
  record,
  picker,
  label,
  value,
  name = W["edit.name"](label, record.title),
  said = () => W["toast.text_saved"](record.title, label),
  multiline = false,
  className,
  fieldClassName,
  children,
}: {
  record: RecordRef;
  picker: PickerOut;
  /** The field's label, in its name and the toast. */
  label: string;
  /** The text as stored. */
  value: string;
  /** The field's accessible name. */
  name?: string;
  /** The toast's words for a text saved. */
  said?: (text: string) => string;
  multiline?: boolean;
  /** The box's type and place. */
  className?: string;
  /** The field's padding, the same as the words'. */
  fieldClassName?: string;
  children: ReactNode | ((openAt: (place: number) => void) => ReactNode);
}) {
  const write = useRecordWrite();
  const undo = useRunUndo();
  const saving = write.saving(record.id, picker);
  const field = useRef<HTMLTextAreaElement>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  /** How much taller the typed text is than the text it opened on, in px. */
  const [grown, setGrown] = useState(0);
  const opened = useRef(0);
  const sent = useRef(false);
  const stored = useRef(value);
  useLayoutEffect(() => {
    stored.current = value;
    // With nothing typed the field follows the stored text, as an Undo sets it back.
    if (draft && draft.text === draft.from && draft.from !== value) hold();
  });

  /** Holds the stored text as it is now; once more is typed, a change leaves it alone. */
  const hold = () => {
    const text = stored.current;
    const el = field.current;
    if (el) {
      const { selectionStart, selectionEnd, scrollTop } = el;
      const same = el.value === text;
      // Set anew, the field's own undo forgets what was typed before.
      el.value = "";
      el.value = text;
      if (same) el.setSelectionRange(selectionStart, selectionEnd);
      opened.current = textHeight(el);
      el.scrollTop = scrollTop;
    }
    setGrown(0);
    setDraft({ from: text, text });
  };
  /** Back to the stored text, held while the field keeps focus. */
  const settle = () => {
    if (document.activeElement === field.current) return hold();
    setGrown(0);
    setDraft(null);
  };
  const save = async (leaving: boolean) => {
    if (!draft || sent.current) return;
    const { from, text } = draft;
    const next = multiline ? text : text.replace(/\s*\n\s*/g, " ").trim();
    const blank = !next.trim();
    if (next === from || (blank && !(picker.nullable && from))) {
      return settle();
    }
    if (leaving && draft.refused === text) return;
    sent.current = true;
    setDraft({ from, text });
    const saved = await write.save(record, picker, {
      value: blank ? null : next,
      from: from || null,
      said: blank ? W["toast.cleared"](record.title, label) : said(next),
    });
    // The saved text comes with the refetch, a timer after it has landed.
    if (saved) await new Promise((done) => window.setTimeout(done));
    // Drawn before another save may go, or one left now would send this text again.
    flushSync(() =>
      saved ? settle() : setDraft({ from, text, refused: text }),
    );
    sent.current = false;
  };
  const leave = useRef(save);
  useLayoutEffect(() => {
    leave.current = save;
  });
  useEffect(() => () => void leave.current(true), []);
  const onKeyDown = (e: KeyboardEvent) => {
    if (e.nativeEvent.isComposing) return;
    const typed = draft && draft.text !== draft.from;
    if (e.key === "z" && (e.metaKey || e.ctrlKey) && !e.shiftKey && !typed) {
      e.preventDefault();
      undo();
    } else if (e.key === "Enter" && (!multiline || e.metaKey || e.ctrlKey)) {
      e.preventDefault();
      void save(false);
    } else if (e.key === "Escape" && typed) {
      // The panel around it stays open.
      e.preventDefault();
      if (!sent.current) settle();
    }
  };

  const open = draft !== null;
  const placed = typeof children === "function";
  return (
    <div
      className={cn(
        "relative",
        draft?.refused !== undefined
          ? "shadow-[inset_0_0_0_2px_var(--destructive)]"
          : "hover:shadow-[inset_0_0_0_1px_var(--border)] has-[textarea:focus]:shadow-[inset_0_0_0_2px_var(--ring)]",
        className,
      )}
    >
      <div
        className={cn(
          // A heading stays the heading while its words are covered.
          open ? (placed ? "invisible" : "opacity-0") : saving && "opacity-60",
        )}
      >
        {placed
          ? children((place) => {
              field.current?.focus({ preventScroll: true });
              field.current?.setSelectionRange(place, place);
            })
          : children}
      </div>
      {grown > 0 && <div style={{ height: grown }} />}
      <textarea
        ref={field}
        rows={1}
        aria-label={name}
        aria-invalid={draft?.refused !== undefined || undefined}
        enterKeyHint={multiline ? undefined : "done"}
        value={draft?.text ?? value}
        readOnly={saving}
        onFocus={() => {
          if (!draft) hold();
        }}
        onChange={(e) => {
          const { value: text } = e.target;
          setGrown(Math.max(0, textHeight(e.target) - opened.current));
          setDraft((d) => ({ ...d, from: d?.from ?? value, text }));
        }}
        onBlur={() => void save(true)}
        onKeyDown={onKeyDown}
        className={cn(
          "absolute inset-0 block size-full resize-none bg-transparent text-foreground outline-none",
          multiline ? "overflow-y-auto" : "overflow-hidden",
          !open && "opacity-0",
          !open && placed && "pointer-events-none",
          open && saving && "opacity-60",
          fieldClassName,
        )}
      />
    </div>
  );
}
