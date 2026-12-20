import {
  AlertTriangle,
  Clock,
  Info,
  type LucideIcon,
  Pencil,
} from "lucide-react";
import {
  Fragment,
  type MouseEvent,
  type ReactNode,
  type Ref,
  useId,
  useState,
} from "react";
import { Link } from "react-router";
import type {
  FieldOut,
  OptionOut,
  RecordListOut,
  RecordResponse,
  Tone,
  TreeNodeOut,
} from "@/api/generated/model";
import { Card } from "@/components/Card";
import { DisclosureButton } from "@/components/ExpandChevron";
import { HistoryList } from "@/components/home/HistoryList";
import {
  Diamond,
  ROW_CONTROLS,
  renderCell,
} from "@/components/home/table/cells";
import { DoneCircle } from "@/components/home/table/DoneCircle";
import { groupColorClasses } from "@/components/home/table/GroupLabel";
import { PersonAvatar } from "@/components/PersonAvatar";
import { ToneBadge } from "@/components/ToneBadge";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import { homeLinkClass } from "@/lib/input-styles";
import { AddLines } from "../AddField";
import { TitleEditor } from "../edit/Editor";
import { TextEditor } from "../edit/TextEditor";
import { LONG_TEXT_BOX, LongText } from "./LongText";
import { RecordActions, WriteButton } from "./RecordActions";
import { RecordRow } from "./RecordRow";
import { listPath } from "./record";
import { isWriteAction, useRecordWrite } from "./useRecordWrite";

/** Where the body renders: beside a list, as a record's own page, or full screen on a phone. */
export type RecordFrame = "panel" | "page" | "phone";

const FLAG_ICONS: Record<Tone, LucideIcon> = {
  destructive: AlertTriangle,
  warning: Clock,
  primary: Info,
  muted: Info,
};

/**
 * A decision's picked options, held for the record they were picked on: another
 * record starts with none.
 */
export function usePicked(recordId: string) {
  const [held, setHeld] = useState<{ id: string; ids: string[] }>({
    id: recordId,
    ids: [],
  });
  const picked = held.id === recordId ? held.ids : [];
  const setPicked = (ids: string[]) => setHeld({ id: recordId, ids });
  return [picked, setPicked] as const;
}

/**
 * A record's mark, drawn only: the record itself takes its changes. A phone's row draws
 * it larger.
 */
export function EntryMark({
  type,
  done,
  avatar,
  touch = false,
}: {
  type: string;
  done: boolean;
  avatar?: RecordResponse["avatar"];
  touch?: boolean;
}) {
  if (avatar) {
    return <PersonAvatar size={touch ? "sm" : "xs"} avatar={avatar} />;
  }
  if (type === "decision") {
    return <Diamond done={done} size={touch ? "md" : "sm"} />;
  }
  if (type !== "task") return null;
  return (
    <span
      aria-hidden
      className={cn(
        "shrink-0 rounded-full border-[1.5px]",
        touch ? "size-6" : "size-3.5",
        done ? "border-primary bg-primary" : "border-muted-foreground",
      )}
    />
  );
}

/** The record's mark: a task's circle, a decision's diamond, an avatar, a phase's swatch. */
export function RecordMark({ record }: { record: RecordResponse }) {
  const write = useRecordWrite();
  const toggle =
    record.toggle && isWriteAction(record.toggle) ? record.toggle : null;
  if (record.type === "task") {
    return (
      <DoneCircle
        size={24}
        done={record.done}
        title={record.title}
        pending={toggle !== null && write.busy(record.id, toggle)}
        toggle={
          toggle
            ? {
                label: toggle.label,
                run: () => void write.act(toggle, record),
              }
            : undefined
        }
      />
    );
  }
  if (record.type === "decision")
    return <Diamond done={record.done} size="md" />;
  if (record.avatar) return <PersonAvatar size="md" avatar={record.avatar} />;
  if (record.color) {
    return (
      <span
        aria-hidden
        className={cn(
          "size-3 shrink-0 rounded-sm",
          groupColorClasses(record.color).fill,
        )}
      />
    );
  }
  return null;
}

/** The status, which opens its menu. */
function StatusBadge({ record }: { record: RecordResponse }) {
  if (!record.status?.text) return null;
  const column = { kind: "status", label: W["record.status"] } as const;
  return renderCell(record.status, null, "fact", column, record);
}

/** Each flag on its tone with its icon. */
function FlagBadges({ flags }: Pick<RecordResponse, "flags">) {
  return flags.map(({ words, tone }) => (
    <ToneBadge key={words} tone={tone} icon={FLAG_ICONS[tone]}>
      <span className="truncate" title={words}>
        {words}
      </span>
    </ToneBadge>
  ));
}

/**
 * The keys of the fields that wait in a record's details: those the read marked `more`
 * when the record opened, so a field just set stays where it is. Give each record its own
 * body, by its id.
 */
function useDetails(record: RecordResponse) {
  const [held] = useState(
    () => new Set(record.fields.filter((f) => f.more).map((f) => f.key)),
  );
  return held;
}

/**
 * The fields of the read, less on a page any that links to a record the crumb names and
 * was not edited there when the record opened, so a save takes none away.
 */
function useShownFields(
  record: RecordResponse,
  frame: RecordFrame,
): FieldOut[] {
  const [named] = useState(() => {
    if (frame !== "page") return new Set<string>();
    const crumbs = new Set(record.crumbs.map((c) => c.link.id));
    return new Set(
      record.fields
        .filter(
          ({ cell }) => !cell.picker && cell.link && crumbs.has(cell.link.id),
        )
        .map((f) => f.key),
    );
  });
  return record.fields.filter((f) => !named.has(f.key));
}

/** A press anywhere in a phone's field opens its editor, as one on its pencil does. */
function openEditor(e: MouseEvent<HTMLElement>) {
  const target = e.target as Element;
  // The editor's own sheet is drawn in the row.
  if (!e.currentTarget.contains(target)) return;
  if (target.closest(`${ROW_CONTROLS}, dialog`)) return;
  const control = e.currentTarget.querySelector<HTMLElement>(
    "[aria-haspopup], textarea",
  );
  control?.focus({ preventScroll: true });
  control?.click();
}

/** Where each frame draws its fields, as `fields` of a definition list. */
function FieldList({
  record,
  frame,
  fields,
}: {
  record: RecordResponse;
  frame: RecordFrame;
  fields: FieldOut[];
}) {
  if (fields.length === 0) return null;
  const value = (field: FieldOut) =>
    renderCell(
      field.cell,
      null,
      frame === "page" ? "fact" : "field",
      field,
      record,
    );
  if (frame === "phone") {
    return (
      <Card padding="none">
        <dl className="text-sm">
          {fields.map((field) => (
            // biome-ignore lint/a11y/noStaticElementInteractions: a larger target for the editor's own button.
            // biome-ignore lint/a11y/useKeyWithClickEvents: as above.
            <div
              key={field.key}
              onClick={field.cell.picker ? openEditor : undefined}
              className="flex min-h-11 items-center gap-3 border-b border-border-muted px-3 last:border-b-0"
            >
              <dt className="w-23 shrink-0 text-muted-foreground">
                {field.label}
              </dt>
              {/* A link's padding makes it a 44 px target and takes no room. */}
              <dd className="min-w-0 flex-1 text-base text-foreground [&_a]:py-3">
                {value(field)}
              </dd>
              {field.cell.picker && (
                <Pencil
                  aria-hidden
                  className="size-3.5 shrink-0 text-muted-foreground"
                />
              )}
            </div>
          ))}
        </dl>
      </Card>
    );
  }
  const page = frame === "page";
  return (
    <dl
      className={
        page
          ? "contents"
          : "grid grid-cols-[116px_minmax(0,1fr)] gap-x-3 gap-y-2 text-sm leading-[22px]"
      }
    >
      {fields.map((field) => (
        <div
          key={field.key}
          className={page ? "flex min-w-0 items-baseline gap-1.5" : "contents"}
        >
          <dt className="shrink-0 text-muted-foreground">{field.label}</dt>
          <dd className="min-w-0 flex-1 text-foreground">{value(field)}</dd>
        </div>
      ))}
    </dl>
  );
}

/** A page's facts, in equal columns, so one saved with other words moves no other. */
const FACTS =
  "grid grid-cols-[repeat(auto-fill,minmax(14rem,1fr))] items-center gap-x-5.5 gap-y-2.5 text-sm leading-[22px]";

/**
 * The record's fields, each edited where it is read: in the panel a label column beside
 * the values, one 30 px row each; on a page columns of facts across the width, the status
 * and the flags in the first cell; on the phone a card of 44 px rows. The fields few need
 * (`details`) wait behind "Show details".
 */
function RecordFields({
  record,
  frame,
  details,
}: {
  record: RecordResponse;
  frame: RecordFrame;
  details: ReadonlySet<string>;
}) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const fields = useShownFields(record, frame);
  const list = (shown: FieldOut[]) => (
    <FieldList record={record} frame={frame} fields={shown} />
  );
  const first = list(fields.filter((f) => !details.has(f.key)));
  const rest = fields.filter((f) => details.has(f.key));
  const page = frame === "page";
  const toggle = details.size > 0 && (
    <DisclosureButton
      expanded={open}
      onToggle={() => setOpen(!open)}
      controls={open ? id : undefined}
      className={cn(page && "-my-1")}
    >
      {W[open ? "record.details_hide" : "record.details_show"]}
    </DisclosureButton>
  );
  const more = open && (
    <div id={id} className={cn(page && FACTS, page && "mt-4")}>
      {list(rest)}
    </div>
  );
  if (page) {
    return (
      // Room over the first line for a fact's ring.
      <div className="@container border-b border-border pt-1 pb-4">
        <div className={FACTS}>
          {record.status?.text && (
            // One line, two columns wide where there are two, and with room for any
            // status: so a save of it moves neither the flags nor the facts.
            <div className="flex min-w-0 gap-1.5 @min-[30rem]:col-span-2">
              <div className="flex min-w-28 shrink-0">
                <StatusBadge record={record} />
              </div>
              <div className="flex min-w-0 gap-1.5 [&>span]:min-w-0 [&>span]:shrink">
                <FlagBadges flags={record.flags} />
              </div>
            </div>
          )}
          {first}
          {toggle}
        </div>
        {more}
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-2 empty:hidden">
      {first}
      {toggle}
      {more}
    </div>
  );
}

/** A part of the body, under its label: notes, a list, the options. */
function Part({
  title,
  className,
  children,
}: {
  title: string | null;
  className?: string;
  children: ReactNode;
}) {
  return (
    <section className={className}>
      {title && (
        <h3 className="mb-1 text-xs font-semibold text-muted-foreground">
          {title}
        </h3>
      )}
      {children}
    </section>
  );
}

/** On a page, words take a wide share of the row and lists a narrow one. */
const WIDE = "min-w-0 flex-[2_1_24rem] max-w-3xl";
const NARROW = "min-w-0 flex-[1_1_16rem]";

/** An item's notes, empty or not: a press in a word opens them there. */
function RecordNotes({
  record,
  className,
}: {
  record: RecordResponse;
  className?: string;
}) {
  if (!record.notes) return null;
  const { label, cell } = record.notes;
  const text = cell.text ?? "";
  return (
    <Part title={label} className={className}>
      {cell.picker && (
        <TextEditor
          record={record}
          picker={cell.picker}
          label={label}
          value={text}
          multiline
          className="rounded-lg bg-background text-sm max-md:text-base"
          // The read box's own border and padding.
          fieldClassName="px-[13px] py-[11px]"
        >
          {text ? (
            (openAt) => <LongText text={text} onPress={openAt} />
          ) : (
            <p className={cn(LONG_TEXT_BOX, "text-muted-foreground")}>
              {W["record.empty_value"]}
            </p>
          )}
        </TextEditor>
      )}
    </Part>
  );
}

function RecordList({
  list,
  touch = false,
  className,
}: {
  list: RecordListOut;
  /** The phone's 56 px rows, edge to edge. */
  touch?: boolean;
  className?: string;
}) {
  const { more } = list;
  return (
    <Part title={list.title} className={className}>
      {list.entries.length === 0 && list.empty && (
        <p className="px-1.5 py-2 text-sm text-muted-foreground">
          {list.empty}
        </p>
      )}
      {(list.entries.length > 0 || list.adds.length > 0) && (
        <ul className={cn(touch && "-mx-4")}>
          {list.entries.map((entry) => (
            <RecordRow
              key={entry.link.id}
              rowId={entry.link.id}
              size={touch ? "touch" : "default"}
              link={entry.link}
              mark={
                <EntryMark
                  type={entry.type}
                  done={entry.done}
                  avatar={entry.avatar}
                  touch={touch}
                />
              }
              title={entry.title}
              done={entry.done}
              status={entry.status}
            />
          ))}
          <AddLines adds={list.adds} touch={touch} />
        </ul>
      )}
      {more && (
        <Link
          to={listPath(more.list, more.query)}
          className={cn(homeLinkClass, "mt-1 inline-block px-1.5 text-sm")}
        >
          {more.label}
        </Link>
      )}
    </Part>
  );
}

/** One option: its pick control while the decision takes one, its words, its answers. */
function OptionRow({
  option,
  input,
  group,
  picked,
  onPick,
  touch,
}: {
  option: OptionOut;
  /** The phone's 56 px row, its control and words one label. */
  touch: boolean;
  /** The pick control, while the decision takes a pick. */
  input: "radio" | "checkbox" | null;
  /** The name of the decision's radio group. */
  group: string;
  picked: boolean;
  onPick: (picked: boolean) => void;
}) {
  const answers = option.actions.filter(isWriteAction);
  return (
    <RecordRow
      size={touch ? "touch" : "default"}
      mark={
        input && (
          <input
            type={input}
            name={input === "radio" ? group : undefined}
            checked={picked}
            onChange={(e) => onPick(e.target.checked)}
            aria-label={option.title}
            className={
              input === "radio"
                ? "size-4 shrink-0 appearance-none rounded-full border-[1.5px] border-muted-foreground bg-card checked:border-[5px] checked:border-primary"
                : "size-4 shrink-0 accent-primary"
            }
          />
        )
      }
      title={option.title}
      meta={
        (option.fallback || option.work_words) && (
          <span className="flex items-center gap-1.5">
            {option.fallback && (
              <ToneBadge tone="muted">{W["record.fallback"]}</ToneBadge>
            )}
            {option.work_words}
          </span>
        )
      }
      status={option.status}
      trail={answers.map((action) => (
        <WriteButton
          key={action.key}
          action={action}
          record={option}
          variant="secondary"
          label={W["row.action_name"](action.label, option.title)}
        />
      ))}
    />
  );
}

/**
 * The rows of the read's tree under `parent`, each followed by the work under it; with
 * `indent`, one level in.
 */
function WorkRows({
  work,
  parent,
  indent = true,
}: {
  work: Map<string, TreeNodeOut[]>;
  parent: string;
  indent?: boolean;
}) {
  const nodes = work.get(parent);
  if (!nodes) return null;
  const rows = nodes.map((node) => (
    <Fragment key={node.id}>
      <RecordRow
        link={{ kind: node.type, id: node.id }}
        mark={<EntryMark type={node.type} done={node.done} />}
        title={node.title}
        done={node.done}
        status={node.status}
      />
      <WorkRows work={work} parent={node.id} />
    </Fragment>
  ));
  return indent ? (
    <li>
      <ul className="pl-6">{rows}</ul>
    </li>
  ) : (
    rows
  );
}

/** A decision's options; on a page, all the work of the read's tree under them. */
function RecordOptions({
  record,
  frame,
  picked,
  onPick,
  className,
}: {
  record: RecordResponse;
  frame: RecordFrame;
  picked: string[];
  onPick: (picked: string[]) => void;
  className?: string;
}) {
  const group = useId();
  if (record.options.length === 0 && record.option_adds.length === 0) {
    return null;
  }
  const input = record.pick
    ? record.pick.value === "any"
      ? "checkbox"
      : "radio"
    : null;
  // The options are rows of their own; the decision's other work follows them.
  const shown = new Set([record.id, ...record.options.map((o) => o.id)]);
  const work = new Map<string, TreeNodeOut[]>();
  for (const node of frame === "page" ? (record.tree?.nodes ?? []) : []) {
    if (shown.has(node.id) || !node.parent_id) continue;
    work.set(node.parent_id, [...(work.get(node.parent_id) ?? []), node]);
  }
  const toggle = (id: string, on: boolean) =>
    onPick(
      input === "radio"
        ? [id]
        : on
          ? [...picked, id]
          : picked.filter((other) => other !== id),
    );
  return (
    <Part title={W["record.options"]} className={className}>
      <ul className={cn(frame === "phone" && "-mx-4")}>
        {record.options.map((option) => (
          <Fragment key={option.id}>
            <OptionRow
              // Where the option's work shows as rows, the rows are its count.
              option={
                work.has(option.id) ? { ...option, work_words: null } : option
              }
              touch={frame === "phone"}
              input={input}
              group={group}
              picked={picked.includes(option.id)}
              onPick={(on) => toggle(option.id, on)}
            />
            <WorkRows work={work} parent={option.id} />
          </Fragment>
        ))}
        <AddLines adds={record.option_adds} touch={frame === "phone"} />
        <WorkRows work={work} parent={record.id} indent={false} />
      </ul>
    </Part>
  );
}

/** A record's History, folded under its count; nothing with none. */
export function RecordHistory({ record }: { record: RecordResponse }) {
  if (record.history_count === 0) return null;
  return (
    <div className="border-t border-border-muted pt-3">
      <HistoryList
        recordId={record.id}
        label={W["record.history"](record.history_count)}
      />
    </div>
  );
}

/**
 * The record's mark, title, status and actions as one group: the panel's `h2`, or the
 * phone's `h1` with the lead actions. On the phone a task's Done is its button, so it
 * has no circle there.
 */
function RecordHead({
  record,
  titleRef,
  picked,
  phone,
}: {
  record: RecordResponse;
  titleRef?: Ref<HTMLHeadingElement>;
  picked: string[];
  phone: boolean;
}) {
  const Title = phone ? "h1" : "h2";
  const look = phone
    ? "text-2xl font-semibold"
    : "text-xl font-bold leading-snug";
  const heading = (
    <Title
      ref={titleRef}
      tabIndex={-1}
      className={cn("min-w-0 break-words text-foreground outline-none", look)}
    >
      {record.title}
    </Title>
  );
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-start gap-3">
        {!(phone && record.type === "task") && (
          <span
            className={cn(
              "flex items-center empty:hidden",
              phone ? "h-8" : "h-7",
            )}
          >
            <RecordMark record={record} />
          </span>
        )}
        {record.title_picker ? (
          <TitleEditor
            record={record}
            picker={record.title_picker}
            className={cn("min-w-0 flex-1", look)}
          >
            {heading}
          </TitleEditor>
        ) : (
          heading
        )}
      </div>
      <div className="flex flex-wrap items-center gap-1.5 empty:hidden">
        <StatusBadge record={record} />
        <FlagBadges flags={record.flags} />
      </div>
      <div className="mt-1 empty:hidden">
        <RecordActions
          record={record}
          picked={picked}
          part={phone ? "lead" : undefined}
        />
      </div>
    </div>
  );
}

/**
 * One record, the same in the panel, on its page and on the phone. In the panel: mark,
 * title, status and actions as one group, then the fields, steps, notes, options, the
 * other lists and History. On a page (whose header holds the title and actions): the
 * status, the flags and the fields as columns of facts, then notes, options and lists
 * sharing a wrapping row; its History goes after the page's work, so the page leaves it out here.
 * On the phone: the title, status and lead actions, the options (under Choose), the
 * fields, the `work`, notes and lists, then History and More last.
 */
export function RecordBody({
  record,
  frame,
  titleRef,
  picked,
  onPick,
  omitLists = [],
  history = true,
  work,
}: {
  record: RecordResponse;
  frame: RecordFrame;
  /** The title, for focus. */
  titleRef?: Ref<HTMLHeadingElement>;
  /** A decision's picked options (`usePicked`), which `choose` sends. */
  picked: string[];
  onPick: (picked: string[]) => void;
  omitLists?: string[];
  history?: boolean;
  /** The phone's list of the record's work, after its fields. */
  work?: ReactNode;
}) {
  const page = frame === "page";
  const details = useDetails(record);
  const notes = <RecordNotes record={record} className={cn(page && WIDE)} />;
  const lists = record.lists.filter((l) => !omitLists.includes(l.key));
  // A project's steps come before its notes; the other lists follow them.
  const steps = lists.filter((l) => l.key === "steps");
  const listParts = (shown: RecordListOut[]) =>
    shown.map((list) => (
      <RecordList key={list.key} list={list} className={cn(page && NARROW)} />
    ));
  const fields = (
    <RecordFields record={record} frame={frame} details={details} />
  );
  const options = (
    <RecordOptions
      record={record}
      frame={frame}
      picked={picked}
      onPick={onPick}
      className={cn(page && WIDE)}
    />
  );
  if (frame === "phone") {
    return (
      <div className="flex flex-col gap-5">
        <RecordHead record={record} titleRef={titleRef} picked={picked} phone />
        {options}
        {fields}
        {work && <div className="-mx-4">{work}</div>}
        {notes}
        {lists.map((list) => (
          <RecordList key={list.key} list={list} touch />
        ))}
        <RecordHistory record={record} />
        <div className="empty:hidden">
          <RecordActions record={record} picked={picked} part="more" />
        </div>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-5">
      {!page && (
        <RecordHead
          record={record}
          titleRef={titleRef}
          picked={picked}
          phone={false}
        />
      )}
      {fields}
      <div
        className={cn(
          page
            ? "flex flex-wrap items-start gap-x-10 gap-y-5 empty:hidden"
            : "contents",
        )}
      >
        {listParts(steps)}
        {notes}
        {options}
        {listParts(lists.filter((l) => !steps.includes(l)))}
      </div>
      {history && <RecordHistory record={record} />}
    </div>
  );
}
