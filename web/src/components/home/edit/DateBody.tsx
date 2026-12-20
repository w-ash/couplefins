import {
  type FocusEventHandler,
  type KeyboardEvent,
  type RefObject,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { DayPicker } from "react-day-picker";
import type { PickerOut } from "@/api/generated/model";
import { Button } from "@/components/Button";
import {
  CALENDAR_CLASSES,
  CALENDAR_LABELS,
  CalendarChevron,
  parseDay,
} from "@/components/calendar";
import { cn } from "@/lib/cn";
import { localISODate, parseDate } from "@/lib/format";
import { W } from "@/lib/home-words";
import { baseInputClass, inputErrorClass } from "@/lib/input-styles";
import type { Edit } from "../record/useRecordWrite";
import { PickerSearch } from "./PickerSearch";

/** A day's, a week day's and a month button's box on the phone: a 44 px target. */
const TOUCH = "max-md:size-11";
const CLASSES = {
  ...CALENDAR_CLASSES,
  day: cn(CALENDAR_CLASSES.day, TOUCH),
  day_button: cn(CALENDAR_CLASSES.day_button, TOUCH),
  weekday: cn(CALENDAR_CLASSES.weekday, "max-md:w-11"),
  button_previous: cn(CALENDAR_CLASSES.button_previous, TOUCH),
  button_next: cn(CALENDAR_CLASSES.button_next, TOUCH),
  month_caption: cn(CALENDAR_CLASSES.month_caption, "max-md:h-11"),
  root: cn(CALENDAR_CLASSES.root, "max-md:mx-auto max-md:w-77"),
  nav: "absolute inset-x-0 top-0 z-[1] flex h-8 items-center justify-between max-md:h-11",
};

/** What a date's editor answers. */
type DateAnswer = Pick<Edit, "value" | "from" | "source" | "why" | "next">;

/** Takes focus into what it draws, as it draws. */
const focusIn = (el: HTMLElement | null) =>
  el?.querySelector("input")?.focus({ preventScroll: true });

type PartRef = RefObject<HTMLInputElement | null>;

/** A typed part of the answer, in its line with its label. */
function Part({
  label,
  hint,
  value,
  onChange,
  ...input
}: {
  label: string;
  hint?: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  onFocus?: FocusEventHandler<HTMLInputElement>;
  ref: PartRef;
}) {
  const id = useId();
  return (
    <div className="max-md:scroll-mb-4">
      <div className="mb-1 flex justify-between text-sm">
        <label htmlFor={id} className="text-muted-foreground">
          {label}
        </label>
        {hint && (
          <span
            id={`${id}-hint`}
            role="alert"
            className="text-destructive-muted-foreground"
          >
            {hint}
          </span>
        )}
      </div>
      <input
        {...input}
        id={id}
        type="text"
        autoComplete="off"
        aria-invalid={hint ? true : undefined}
        aria-describedby={hint ? `${id}-hint` : undefined}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className={cn(
          "w-full max-md:text-base",
          baseInputClass,
          hint && inputErrorClass,
        )}
      />
    </div>
  );
}

/**
 * A date's editor: the date typed or picked from a month, then its source and its why
 * when the picker asks for them, then what a first date asks next. A day picked, or
 * Enter, saves once every part is there, and else goes to the first empty part. However
 * it is left, it saves a whole answer, and says what is missing (`onUnfinished`) of a
 * date picked or typed and not whole; `cancelled`, it does neither.
 */
export function DateBody({
  label,
  value,
  picker,
  cancelled,
  close,
  onUnfinished,
  onSave,
}: {
  label: string;
  value: string | null;
  picker: PickerOut;
  cancelled: RefObject<boolean>;
  close: () => void;
  onUnfinished: (why: string) => void;
  onSave: (answer: DateAnswer) => void;
}) {
  // The date and source it opened on: another person's change leaves the draft alone.
  const [from] = useState({ value, source: picker.source?.trim() ?? "" });
  const [typed, setTyped] = useState(value ?? "");
  const [source, setSource] = useState(from.source);
  const [why, setWhy] = useState("");
  const [month, setMonth] = useState(() =>
    value ? parseDate(value) : new Date(),
  );
  /** A date not yet one was entered. */
  const [refused, setRefused] = useState(false);
  /** What comes next is being asked. */
  const [asking, setAsking] = useState(false);
  /** The part to go to, once the calendar has put focus on the day picked. */
  const [goTo, setGoTo] = useState<{ part: PartRef } | null>(null);
  useEffect(() => {
    const part = goTo?.part.current;
    part?.focus({ preventScroll: true });
    // The phone's sheet scrolls, so the part comes into view with its label.
    part?.parentElement?.scrollIntoView({ block: "nearest" });
  }, [goTo]);
  const dateInput = useRef<HTMLInputElement>(null);
  const sourceInput = useRef<HTMLInputElement>(null);
  const whyInput = useRef<HTMLInputElement>(null);

  const answer = (day: string | null, next?: string | null): DateAnswer => ({
    value: day,
    from: from.value,
    source: source.trim() || undefined,
    why: why.trim() || undefined,
    next,
  });
  /** The day typed: null for none, undefined for words that are no day. */
  const day = typed.trim() ? (parseDay(typed, picker.past) ?? undefined) : null;
  const changes = (next: string | null) =>
    next !== from.value || (next !== null && source.trim() !== from.source);
  /** The parts asked for and still empty, besides the date. */
  const empty = [
    picker.source_required && !source.trim()
      ? { part: sourceInput, label: W["date.source"] }
      : null,
    picker.why_required && !why.trim()
      ? { part: whyInput, label: W["date.why"] }
      : null,
  ].filter((e) => e !== null);

  // However the editor goes (closed, or away with its row or page), this runs once.
  const leave = useRef(() => {});
  useLayoutEffect(() => {
    leave.current = () => {
      if (day === undefined) {
        onUnfinished(W["date.not_a_day"](label, typed.trim()));
      } else if (changes(day) && (day !== null || picker.nullable)) {
        const missing: string[] = empty.map((e) => e.label);
        if (picker.next && day !== null) missing.push(picker.next.label);
        if (missing.length > 0) onUnfinished(W["date.missing"](label, missing));
        else onSave(answer(day));
      }
    };
  });
  useEffect(() => {
    cancelled.current = false;
    return () => {
      if (!cancelled.current) leave.current();
    };
  }, [cancelled]);
  const finish = (whole: DateAnswer | null) => {
    leave.current = () => whole && onSave(whole);
    close();
  };

  const enter = (next: string | null | undefined) => {
    if (next === undefined || (next === null && !picker.nullable)) {
      setRefused(true);
      setGoTo({ part: dateInput });
      return;
    }
    setTyped(next ?? "");
    if (!changes(next)) finish(null);
    else if (empty.length > 0) setGoTo(empty[0]);
    else if (picker.next && next !== null) setAsking(true);
    else finish(answer(next));
  };
  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key !== "Enter" || !(e.target instanceof HTMLInputElement)) return;
    e.preventDefault();
    enter(day);
  };

  if (asking && picker.next) {
    const { label: what, picker: asked } = picker.next;
    const list = asked.pickers_key;
    return (
      <fieldset
        ref={focusIn}
        aria-label={what}
        className="w-72 p-1 max-md:w-full max-md:p-0"
      >
        <p className="px-2 py-1.5 text-sm font-medium">{what}</p>
        {list && (
          <PickerSearch
            choices={(pickers) => pickers[list]}
            onPick={(choice) => finish(answer(day ?? null, choice.value))}
          />
        )}
      </fieldset>
    );
  }
  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: it hears Enter from its inputs.
    <div
      onKeyDown={onKeyDown}
      className="flex gap-4 p-3 max-md:flex-col max-md:gap-3 max-md:p-0"
    >
      <div className="flex w-63 flex-col gap-3 max-md:w-full">
        <div className="flex items-end gap-2">
          <div className="min-w-0 flex-1">
            <Part
              ref={dateInput}
              label={label}
              hint={refused ? W["date.invalid"] : undefined}
              placeholder={W["date.placeholder"]}
              // Typing replaces the date it opened on.
              onFocus={(e) => e.target.select()}
              value={typed}
              onChange={(text) => {
                setTyped(text);
                setRefused(false);
                const found = parseDay(text, picker.past);
                if (found) setMonth(parseDate(found));
              }}
            />
          </div>
          {picker.nullable && from.value !== null && (
            <Button
              variant="quiet"
              className="h-11"
              onClick={() => enter(null)}
            >
              {W["edit.clear"]}
            </Button>
          )}
        </div>
        <DayPicker
          mode="single"
          required
          fixedWeeks
          selected={day ? parseDate(day) : undefined}
          onSelect={(picked) => enter(localISODate(picked))}
          month={month}
          onMonthChange={setMonth}
          classNames={CLASSES}
          labels={CALENDAR_LABELS}
          components={{ Chevron: CalendarChevron }}
        />
      </div>
      {/* Beside the month, so the layer fits over or under any row. */}
      {(picker.source_required || picker.why_required) && (
        <div className="flex w-52 flex-col gap-3 max-md:w-full">
          {picker.source_required && (
            <Part
              ref={sourceInput}
              label={W["date.source"]}
              placeholder={W["date.source_placeholder"]}
              value={source}
              onChange={setSource}
            />
          )}
          {picker.why_required && (
            <Part
              ref={whyInput}
              label={W["date.needed"](W["date.why"])}
              value={why}
              onChange={setWhy}
            />
          )}
        </div>
      )}
    </div>
  );
}
