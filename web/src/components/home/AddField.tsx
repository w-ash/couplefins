import { Plus } from "lucide-react";
import { type KeyboardEvent, useLayoutEffect, useRef, useState } from "react";
import type { AddOut } from "@/api/generated/model";
import { useUndoKey, useUndoToast } from "@/components/UndoToast";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import { INSET_FOCUS } from "@/lib/input-styles";
import { useTypedAdds } from "@/lib/typed-adds";
import { showRow, useAddPlace, useAskAdd } from "./AddDialog";
import { TOUCH_MARK, TOUCH_ROW } from "./record/RecordRow";
import { useRecordWrite } from "./record/useRecordWrite";

/** What an Add makes, as a key. */
export const addKey = ({ type, defaults }: AddOut) =>
  JSON.stringify([type, defaults]);

interface AddProps {
  add: AddOut;
  /** The group it adds to, where its list does not name it: its description. */
  group?: string;
  className: string;
}

/** An Add: a field for the new record's name, or the button of its dialog. */
export function AddField({ className, ...props }: AddProps) {
  const look = cn("min-w-0 flex-1 truncate text-left", className);
  return props.add.ask ? (
    <AskButton {...props} className={look} />
  ) : (
    <NameField {...props} className={look} />
  );
}

function AskButton({ add, group, className }: AddProps) {
  const ask = useAskAdd();
  return (
    <button
      type="button"
      aria-description={group}
      onClick={() => ask(add)}
      className={cn(
        "text-muted-foreground hover:text-foreground",
        INSET_FOCUS,
        className,
      )}
    >
      {add.label}
    </button>
  );
}

/** Nothing typed, and nothing refused. */
const NONE: string[] = [];

/** Watches whether a scroll takes `el` out of view; the answer ends the watch. */
function watchView(el: HTMLElement | null): () => boolean {
  let seen = true;
  const onScroll = ({ target }: Event) => {
    if (!el || !(target instanceof Element) || !target.contains(el)) return;
    const pane = target.getBoundingClientRect();
    const box = el.getBoundingClientRect();
    seen = box.top < pane.bottom && box.bottom > pane.top;
  };
  document.addEventListener("scroll", onScroll, true);
  return () => {
    document.removeEventListener("scroll", onScroll, true);
    return seen;
  };
}

/**
 * The Add row itself is the field, so nothing moves as it opens. Enter alone adds: it
 * takes the text and clears the field at once, for the next name to be typed while the
 * first is sent. Once the new row shows, the field it pushed on comes back into view,
 * unless the person scrolled it away. A refused name comes back, ringed, as soon as the
 * field has no other; the toast names it at once.
 * Leaving keeps the text, with a quiet ring, and Escape clears it. With nothing typed
 * Cmd+Z or Ctrl+Z runs the toast's Undo. A field that goes away while it is typed in
 * says so.
 */
function NameField({ add, group, className }: AddProps) {
  const write = useRecordWrite();
  const undoKey = useUndoKey();
  const say = useUndoToast();
  const key = `${useAddPlace()} ${addKey(add)}`;
  const [text = "", ...waiting] = useTypedAdds((typed) => typed[key] ?? NONE);
  const setNames = (names: string[]) => useTypedAdds.setState({ [key]: names });
  const [refused, setRefused] = useState<string | null>(null);
  const field = useRef<HTMLInputElement>(null);

  const gone = useRef(() => {});
  useLayoutEffect(() => {
    gone.current = () => {
      const name = text.trim();
      if (name) say(W["toast.not_added"](name));
    };
  });
  useLayoutEffect(() => {
    const el = field.current;
    return () => {
      if (document.activeElement === el) gone.current();
    };
  }, []);

  /** Puts the first of the refused `names` in the field, which is empty. */
  const bringBack = (names: string[]) => {
    setNames(names);
    setRefused(names[0] ?? null);
  };
  const save = async () => {
    const name = text.trim();
    bringBack(waiting);
    if (!name) return;
    const inView = watchView(field.current);
    const { id, error } = await write.create(add, name);
    const seen = inView();
    if (error) {
      const [typed, ...refusals] = useTypedAdds.getState()[key] ?? NONE;
      if (typed) setNames([typed, ...refusals, name]);
      else bringBack([...refusals, name]);
    } else if (id && seen && document.activeElement === field.current) {
      showRow(field.current);
    }
  };
  const onKeyDown = (e: KeyboardEvent) => {
    if (e.nativeEvent.isComposing) return;
    if (!text && undoKey(e)) return;
    if (e.key === "Enter") {
      e.preventDefault();
      void save();
    } else if (e.key === "Escape" && (text || waiting.length > 0)) {
      // The panel around it stays open.
      e.preventDefault();
      bringBack(waiting);
    }
  };
  const invalid = text !== "" && refused === text;
  return (
    <input
      ref={field}
      type="text"
      autoComplete="off"
      enterKeyHint="done"
      aria-label={add.label}
      aria-description={group}
      aria-invalid={invalid || undefined}
      placeholder={add.label}
      value={text}
      onChange={(e) => setNames([e.target.value, ...waiting])}
      onKeyDown={onKeyDown}
      className={cn(
        "bg-transparent text-foreground outline-none placeholder:text-muted-foreground hover:placeholder:text-foreground",
        invalid
          ? "shadow-[inset_0_0_0_2px_var(--destructive)]"
          : "focus:shadow-[inset_0_0_0_2px_var(--ring)]",
        text &&
          !invalid &&
          "not-focus:shadow-[inset_0_0_0_1px_var(--muted-foreground)]",
        className,
      )}
    />
  );
}

/** The Adds at the foot of a list of `RecordRow`, a row for each. */
export function AddLines({
  adds,
  touch = false,
}: {
  adds: AddOut[];
  touch?: boolean;
}) {
  return adds.map((add) => (
    <li
      key={addKey(add)}
      className={
        touch
          ? TOUCH_ROW
          : "flex min-h-9 items-center gap-2 rounded-md px-1.5 text-sm hover:bg-muted/50"
      }
    >
      <span
        className={touch ? TOUCH_MARK : "flex w-[22px] shrink-0 justify-center"}
      >
        <Plus
          aria-hidden
          className={cn("text-muted-foreground", touch ? "size-5" : "size-4")}
        />
      </span>
      <AddField
        add={add}
        // Its words stand under the titles above, with room in its ring.
        className={cn(
          "-ml-1.5 self-stretch rounded-sm px-1.5",
          touch && "text-base",
        )}
      />
    </li>
  ));
}
