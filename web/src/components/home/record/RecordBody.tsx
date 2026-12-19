import { AlertTriangle, Clock, Info, type LucideIcon } from "lucide-react";
import { Fragment, type ReactNode, type Ref, useId, useState } from "react";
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
import { Diamond, hasValue, renderCell } from "@/components/home/table/cells";
import { DoneCircle } from "@/components/home/table/DoneCircle";
import { groupColorClasses } from "@/components/home/table/GroupLabel";
import { PersonAvatar } from "@/components/PersonAvatar";
import { ToneBadge } from "@/components/ToneBadge";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import { homeLinkClass } from "@/lib/input-styles";
import { LongText } from "./LongText";
import { RecordActions, StatusButton } from "./RecordActions";
import { RecordRow } from "./RecordRow";
import { listPath } from "./record";
import { isStatusAction, useRecordWrite } from "./useRecordWrite";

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
 * A list entry's mark, drawn only: the entry's own record takes its changes. On the
 * phone's rows it is the size of the phone list's marks.
 */
function EntryMark({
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
    record.toggle && isStatusAction(record.toggle) ? record.toggle : null;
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
                run: () =>
                  void write.run({
                    action: toggle,
                    id: record.id,
                    title: record.title,
                  }),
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

/** The status, then each flag, each on its tone with its icon. */
function StatusBadges({ record }: { record: RecordResponse }) {
  const { status, flags } = record;
  return (
    <>
      {status?.text && (
        <ToneBadge tone={status.tone ?? "muted"}>{status.text}</ToneBadge>
      )}
      {flags.map((flag) => (
        <ToneBadge
          key={flag.words}
          tone={flag.tone}
          icon={FLAG_ICONS[flag.tone]}
        >
          {flag.words}
        </ToneBadge>
      ))}
    </>
  );
}

/** The fields the read sends, less on a page any field that links to a record the crumb names. */
function shownFields(record: RecordResponse, frame: RecordFrame): FieldOut[] {
  if (frame !== "page") return record.fields;
  const crumbs = new Set(record.crumbs.map((c) => c.link.id));
  return record.fields.filter(
    (f) => !(f.cell.link && crumbs.has(f.cell.link.id)),
  );
}

/**
 * The record's fields: in the panel a label column beside the values, one 30 px row
 * each; on a page one wrapping row of facts across the width, opened by the status; on
 * the phone a card of 44 px rows, of `fields` alone.
 */
function RecordFields({
  record,
  frame,
  fields = shownFields(record, frame),
}: {
  record: RecordResponse;
  frame: RecordFrame;
  fields?: FieldOut[];
}) {
  if (frame === "phone") {
    if (fields.length === 0) return null;
    return (
      <Card padding="none">
        <dl className="text-sm">
          {fields.map((field) => (
            <div
              key={field.key}
              className="flex min-h-11 items-center gap-3 border-b border-border-muted px-3 last:border-b-0"
            >
              <dt className="w-23 shrink-0 text-muted-foreground">
                {field.label}
              </dt>
              {/* A link fills the row's height: a 44 px target. */}
              <dd className="min-w-0 flex-1 text-foreground [&_a]:inline-flex [&_a]:min-h-11 [&_a]:items-center">
                {renderCell(field.cell, null, "field", { kind: field.kind })}
              </dd>
            </div>
          ))}
        </dl>
      </Card>
    );
  }
  const items = fields.map((field) => (
    <div
      key={field.key}
      className={
        frame === "page" ? "flex min-w-0 items-baseline gap-1.5" : "contents"
      }
    >
      <dt className="shrink-0 text-muted-foreground">{field.label}</dt>
      <dd className="min-w-0 text-foreground">
        {renderCell(field.cell, null, "field", { kind: field.kind })}
      </dd>
    </div>
  ));
  if (frame === "panel") {
    if (fields.length === 0) return null;
    return (
      <dl className="grid grid-cols-[116px_minmax(0,1fr)] gap-x-3 gap-y-2 text-sm leading-[22px]">
        {items}
      </dl>
    );
  }
  return (
    <div className="flex flex-wrap items-center gap-x-5.5 gap-y-2.5 border-b border-border pb-4 text-sm leading-[22px]">
      <StatusBadges record={record} />
      <dl className="contents">{items}</dl>
    </div>
  );
}

/** A labelled part of the body: notes, a list, the options. */
function Part({
  title,
  className,
  children,
}: {
  title: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <section className={className}>
      <h3 className="mb-1 text-xs font-semibold text-muted-foreground">
        {title}
      </h3>
      {children}
    </section>
  );
}

/** On a page, words take a wide share of the row and lists a narrow one. */
const WIDE = "min-w-0 flex-[2_1_24rem] max-w-3xl";
const NARROW = "min-w-0 flex-[1_1_16rem]";

function RecordNotes({
  record,
  className,
}: {
  record: RecordResponse;
  className?: string;
}) {
  if (!record.notes) return null;
  return (
    <Part title={W["record.notes"]} className={className}>
      <LongText text={record.notes} />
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
      {list.entries.length === 0 ? (
        list.empty && (
          <p className="px-1.5 py-2 text-sm text-muted-foreground">
            {list.empty}
          </p>
        )
      ) : (
        <ul className={cn(touch && "-mx-4")}>
          {list.entries.map((entry) => (
            <RecordRow
              key={entry.link.id}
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
  const answers = option.actions.filter(isStatusAction);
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
        <StatusButton
          key={action.key}
          action={action}
          id={option.id}
          title={option.title}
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
  if (record.options.length === 0) return null;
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
        <Title
          ref={titleRef}
          tabIndex={-1}
          className={cn(
            "min-w-0 break-words text-foreground outline-none",
            phone ? "text-2xl font-semibold" : "text-xl font-bold leading-snug",
          )}
        >
          {record.title}
        </Title>
      </div>
      <div className="flex flex-wrap items-center gap-1.5 empty:hidden">
        <StatusBadges record={record} />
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
 * status and the fields as one row of facts, then notes, options and lists sharing a
 * wrapping row; its History goes after the page's work, so the page leaves it out here.
 * On the phone: the title, status and lead actions, the options (under Choose), the
 * fields that hold a value, the `work` and lists, then "Show details" for the rest and
 * More last.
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
  const lists = record.lists.filter((l) => !omitLists.includes(l.key));
  // A project's steps come before its notes; the other lists follow them.
  const steps = lists.filter((l) => l.key === "steps");
  const listParts = (shown: RecordListOut[]) =>
    shown.map((list) => (
      <RecordList key={list.key} list={list} className={cn(page && NARROW)} />
    ));
  if (frame === "phone") {
    return (
      <PhoneBody
        record={record}
        titleRef={titleRef}
        picked={picked}
        onPick={onPick}
        lists={lists}
        work={work}
      />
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
      <RecordFields record={record} frame={frame} />
      <div
        className={cn(
          page
            ? "flex flex-wrap items-start gap-x-10 gap-y-5 empty:hidden"
            : "contents",
        )}
      >
        {listParts(steps)}
        <RecordNotes record={record} className={cn(page && WIDE)} />
        <RecordOptions
          record={record}
          frame={frame}
          picked={picked}
          onPick={onPick}
          className={cn(page && WIDE)}
        />
        {listParts(lists.filter((l) => !steps.includes(l)))}
      </div>
      {history && <RecordHistory record={record} />}
    </div>
  );
}

/** The phone's record body, in the order `RecordBody` gives. */
function PhoneBody({
  record,
  titleRef,
  picked,
  onPick,
  lists,
  work,
}: {
  record: RecordResponse;
  titleRef?: Ref<HTMLHeadingElement>;
  picked: string[];
  onPick: (picked: string[]) => void;
  lists: RecordListOut[];
  work?: ReactNode;
}) {
  const [details, setDetails] = useState(false);
  const detailsId = useId();
  const filled = (f: FieldOut) => hasValue(f.cell, f.kind);
  const empty = record.fields.filter((f) => !filled(f));
  const rest = empty.length > 0 || !!record.notes || record.history_count > 0;
  return (
    <div className="flex flex-col gap-5">
      <RecordHead record={record} titleRef={titleRef} picked={picked} phone />
      <RecordOptions
        record={record}
        frame="phone"
        picked={picked}
        onPick={onPick}
      />
      <RecordFields
        record={record}
        frame="phone"
        fields={record.fields.filter(filled)}
      />
      {work && <div className="-mx-4">{work}</div>}
      {lists.map((list) => (
        <RecordList key={list.key} list={list} touch />
      ))}
      {rest && (
        <div>
          <DisclosureButton
            expanded={details}
            onToggle={() => setDetails(!details)}
            controls={details ? detailsId : undefined}
          >
            {W[details ? "record.details_hide" : "record.details_show"]}
          </DisclosureButton>
          {details && (
            <div id={detailsId} className="mt-2 flex flex-col gap-5">
              <RecordFields record={record} frame="phone" fields={empty} />
              <RecordNotes record={record} />
              <RecordHistory record={record} />
            </div>
          )}
        </div>
      )}
      <div className="empty:hidden">
        <RecordActions record={record} picked={picked} part="more" />
      </div>
    </div>
  );
}
