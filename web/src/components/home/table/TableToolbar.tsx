import { Columns3, Group, ListFilter, Search, X } from "lucide-react";
import {
  type ChangeEvent,
  type KeyboardEvent,
  type ReactNode,
  type RefObject,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import type { ListResponse } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { CheckList } from "@/components/CheckList";
import { RemovableChip } from "@/components/Combobox";
import { IconButton } from "@/components/IconButton";
import { Kbd } from "@/components/Kbd";
import { MenuItem, MenuSeparator } from "@/components/MenuItem";
import { ResponsivePopover } from "@/components/ResponsivePopover";
import { SegmentedControl } from "@/components/SegmentedControl";
import { useKeyboardShortcut } from "@/hooks/useKeyboardShortcut";
import { useSearchParam, useSearchParamList } from "@/hooks/useSearchParam";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import { baseInputClass } from "@/lib/input-styles";
import {
  type Density,
  isLead,
  isTitle,
  useShownLayout,
  useTableLayout,
} from "./useTableLayout";

const TOOLBAR_SHAPE =
  "inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-sm font-medium disabled:pointer-events-none disabled:opacity-50";
/** A toolbar button: quiet until hovered or open. */
export const TOOLBAR_BUTTON = `${TOOLBAR_SHAPE} text-muted-foreground hover:bg-muted hover:text-foreground aria-expanded:bg-muted aria-expanded:text-foreground`;
/** A toolbar button whose control has a value set, as Filter with a filter on. */
const TOOLBAR_BUTTON_ON = `${TOOLBAR_SHAPE} bg-accent text-accent-foreground`;

export type ToolbarControl = "search" | "filter" | "group" | "columns";
const ALL_CONTROLS: ToolbarControl[] = ["search", "filter", "group", "columns"];

/** How long typing rests before the search applies. */
const SEARCH_DELAY_MS = 250;

/** A filter's URL value: its key and the option's value. */
const filterValue = (key: string, value: string) => `${key}:${value}`;

/**
 * The list's search: typing applies once it rests, Escape or the X clears it. The
 * phone's `touch` box fills its row with 16 px text and a 44 px X, takes focus when
 * `focused` turns on, and its X also closes it (`onClose`).
 */
export function SearchBox({
  page,
  touch = false,
  focused = false,
  onClose,
}: {
  page: string;
  touch?: boolean;
  focused?: boolean;
  onClose?: () => void;
}) {
  const [q, setQ] = useSearchParam("q");
  const [text, setText] = useState(q);
  const inputRef = useRef<HTMLInputElement>(null);
  const applied = useRef(q);

  // A search changed elsewhere (as by the empty state's Clear search) shows here.
  useEffect(() => {
    if (q === applied.current) return;
    applied.current = q;
    setText(q);
  }, [q]);
  useEffect(() => {
    const next = text.trim();
    if (next === applied.current) return;
    const timer = window.setTimeout(() => {
      applied.current = next;
      setQ(next || null);
    }, SEARCH_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [text, setQ]);
  useKeyboardShortcut(["/"], () => inputRef.current?.focus());
  useEffect(() => {
    if (focused) inputRef.current?.focus();
  }, [focused]);

  const clear = () => {
    setText("");
    applied.current = "";
    setQ(null);
  };
  const input = {
    ref: inputRef,
    type: "text",
    value: text,
    onChange: (e: ChangeEvent<HTMLInputElement>) => setText(e.target.value),
    onKeyDown: (e: KeyboardEvent<HTMLInputElement>) => {
      if (e.key !== "Escape" || !text) return;
      e.preventDefault();
      e.stopPropagation();
      clear();
    },
    "aria-label": W["search.name"](page),
    placeholder: W["search.placeholder"],
    "data-toolbar-control": "search",
  };

  if (touch) {
    return (
      <div className="flex min-w-0 flex-1 items-center gap-1">
        <input
          {...input}
          className={cn(baseInputClass, "min-w-0 flex-1 max-md:text-base")}
        />
        <IconButton
          label={W["state.clear_search"]}
          tooltip={W["search.clear_tip"]}
          icon={X}
          onClick={() => {
            clear();
            onClose?.();
          }}
        />
      </div>
    );
  }
  return (
    <label className="flex h-8 w-60 items-center gap-1.5 rounded-lg border border-input bg-card px-2.5 focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-ring">
      <Search aria-hidden className="size-4 shrink-0 text-muted-foreground" />
      <input
        {...input}
        className="min-w-0 flex-1 bg-transparent text-sm text-foreground outline-none placeholder:text-muted-foreground"
      />
      {text ? (
        <IconButton
          label={W["state.clear_search"]}
          tooltip={W["search.clear_tip"]}
          icon={X}
          onClick={() => {
            clear();
            inputRef.current?.focus();
          }}
          className="size-6 sm:size-6"
        />
      ) : (
        <Kbd>{W["search.key"]}</Kbd>
      )}
    </label>
  );
}

function FilterMenu({
  read,
  values,
  setValues,
}: {
  read: ListResponse | undefined;
  values: string[];
  setValues: (values: readonly string[]) => void;
}) {
  const headId = useId();
  const filters = read?.controls.filters ?? [];
  // The dialog opens on its first option, so one Enter cannot clear every filter.
  const firstOption = useRef<HTMLElement | null>(null);
  return (
    <ResponsivePopover
      role="dialog"
      title={W["toolbar.filter"]}
      initialFocus={firstOption}
      disabled={!read}
      popoverClassName="w-80 overflow-hidden"
      triggerClassName={values.length > 0 ? TOOLBAR_BUTTON_ON : TOOLBAR_BUTTON}
      trigger={
        <>
          <ListFilter aria-hidden className="size-4" />
          {W["toolbar.filter"]}
        </>
      }
    >
      {() => (
        <>
          <div className="flex h-10 items-center justify-end px-3">
            <Button
              variant="quiet"
              disabled={values.length === 0}
              onClick={() => setValues([])}
            >
              {W["filter.clear"]}
            </Button>
          </div>
          <div
            ref={(el) => {
              firstOption.current = el?.querySelector("input") ?? null;
            }}
            className="max-h-[70vh] overflow-y-auto p-1"
          >
            {filters.map((filter) => {
              const id = `${headId}-${filter.key}`;
              return (
                <section key={filter.key}>
                  <h3
                    id={id}
                    className="px-2 pt-2 pb-1 text-xs font-medium text-muted-foreground"
                  >
                    {filter.label}
                  </h3>
                  <CheckList
                    labelledBy={id}
                    options={filter.options}
                    checked={values
                      .filter((v) => v.startsWith(`${filter.key}:`))
                      .map((v) => v.slice(filter.key.length + 1))}
                    onToggle={(value) => {
                      const v = filterValue(filter.key, value);
                      setValues(
                        values.includes(v)
                          ? values.filter((x) => x !== v)
                          : [...values, v],
                      );
                    }}
                    empty={W["filter.none"]}
                  />
                </section>
              );
            })}
          </div>
        </>
      )}
    </ResponsivePopover>
  );
}

/** One chip per filter with values set; removing one moves focus to the next chip, else to Filter. */
function FilterChips({
  read,
  values,
  setValues,
  filterRef,
}: {
  read: ListResponse;
  values: string[];
  setValues: (values: readonly string[]) => void;
  filterRef: RefObject<HTMLElement | null>;
}) {
  const chipsRef = useRef<HTMLSpanElement>(null);
  const refocus = useRef<number | null>(null);
  const chips = read.controls.filters
    .map((filter) => {
      const set = values.filter((v) => v.startsWith(`${filter.key}:`));
      const labels = set.map((v) => {
        const value = v.slice(filter.key.length + 1);
        return filter.options.find((o) => o.value === value)?.label ?? value;
      });
      return { filter, set, labels };
    })
    .filter((chip) => chip.set.length > 0);

  useLayoutEffect(() => {
    const at = refocus.current;
    if (at === null) return;
    refocus.current = null;
    const buttons = chipsRef.current?.querySelectorAll("button") ?? [];
    (
      buttons[Math.min(at, buttons.length - 1)] ??
      filterRef.current?.querySelector("button")
    )?.focus();
  });

  if (chips.length === 0) return null;
  return (
    <span ref={chipsRef} className="flex flex-wrap items-center gap-1.5">
      {chips.map(({ filter, set, labels }, i) => (
        <RemovableChip
          key={filter.key}
          label={W["toolbar.chip"](filter.label, labels.join(", "))}
          onRemove={() => {
            refocus.current = i;
            setValues(values.filter((v) => !set.includes(v)));
          }}
        />
      ))}
    </span>
  );
}

function GroupMenu({
  read,
  kind,
}: {
  read: ListResponse | undefined;
  kind: string;
}) {
  const view = read?.controls.views.find((v) => v.key === read.view);
  const [, setGroup] = useSearchParam("group", view?.group ?? "");
  const { setFolded, setExpanded } = useTableLayout(kind);
  return (
    <ResponsivePopover
      role="menu"
      title={W["toolbar.group"]}
      disabled={!read}
      triggerClassName={TOOLBAR_BUTTON}
      trigger={
        <>
          <Group aria-hidden className="size-4" />
          {W["toolbar.group"]}
        </>
      }
    >
      {() => {
        if (!read) return null;
        const top = read.groups.filter((g) => !g.parent_key);
        const withSteps = read.rows.filter((r) => r.has_children);
        return (
          <>
            {read.controls.group_bys.map((g) => (
              <MenuItem
                key={g.key}
                checked={g.key === read.group}
                onSelect={() => setGroup(g.key)}
              >
                {g.label}
              </MenuItem>
            ))}
            <MenuSeparator />
            <MenuItem onSelect={() => setFolded(read.group, top, true)}>
              {W["group.fold_all"]}
            </MenuItem>
            <MenuItem onSelect={() => setFolded(read.group, top, false)}>
              {W["group.unfold_all"]}
            </MenuItem>
            {withSteps.length > 0 && (
              <>
                <MenuItem
                  onSelect={() => setExpanded(withSteps.map((r) => r.id))}
                >
                  {W["group.show_steps"]}
                </MenuItem>
                <MenuItem onSelect={() => setExpanded([])}>
                  {W["group.hide_steps"]}
                </MenuItem>
              </>
            )}
          </>
        );
      }}
    </ResponsivePopover>
  );
}

function ColumnsMenu({
  read,
  kind,
}: {
  read: ListResponse | undefined;
  kind: string;
}) {
  const layout = useTableLayout(kind);
  const { shown, dropped } = useShownLayout(kind);
  const headId = useId();
  const columns = (read?.columns ?? []).filter((c) => !isLead(c));
  // A column is on when it shows, or when it would show but has no room.
  const on = (key: string) =>
    shown.some((c) => c.key === key) || dropped.includes(key);
  const someHidden = layout.someHidden;
  return (
    <ResponsivePopover
      role="dialog"
      title={W["toolbar.columns"]}
      disabled={!read}
      align="end"
      popoverClassName="w-72 overflow-hidden"
      triggerLabel={someHidden ? W["toolbar.columns_name"] : undefined}
      triggerClassName={TOOLBAR_BUTTON}
      trigger={
        <>
          <Columns3 aria-hidden className="size-4" />
          {W["toolbar.columns"]}
          {someHidden && (
            <span aria-hidden className="size-1.5 rounded-full bg-primary" />
          )}
        </>
      }
    >
      {() => (
        <div className="p-1">
          <span id={headId} className="sr-only">
            {W["toolbar.columns"]}
          </span>
          <CheckList
            labelledBy={headId}
            searchFrom={Number.POSITIVE_INFINITY}
            empty=""
            options={columns.map((c) => ({
              value: c.key,
              label: c.label,
              disabled: isTitle(c),
              note: dropped.includes(c.key)
                ? W["columns.no_room"]
                : !on(c.key) && c.grouped
                  ? W["columns.grouped"]
                  : undefined,
            }))}
            checked={columns
              .filter((c) => isTitle(c) || on(c.key))
              .map((c) => c.key)}
            onToggle={(key) => {
              const column = columns.find((c) => c.key === key);
              if (column && !isTitle(column)) layout.setShown(column, !on(key));
            }}
          />
          <MenuSeparator />
          <div className="flex items-center justify-between gap-2 px-1 py-1">
            <SegmentedControl<Density>
              size="sm"
              label={W["toolbar.rows"]}
              value={layout.density}
              onChange={layout.setDensity}
              options={[
                { value: "compact", label: W["rows.compact"] },
                { value: "comfortable", label: W["rows.comfortable"] },
              ]}
            />
            <Button
              variant="quiet"
              disabled={!layout.chosen}
              onClick={layout.reset}
            >
              {W["columns.reset"]}
            </Button>
          </div>
        </div>
      )}
    </ResponsivePopover>
  );
}

/**
 * The toolbar over a Home table: search, Filter with its chips, Group and Columns, then
 * the page's `note`. Each writes the URL or the table's stored layout; until the read
 * loads, the menus are drawn off. Once it has, Filter hides with no filters, and Group
 * with fewer than two groupings.
 */
export function TableToolbar({
  read,
  kind,
  page,
  controls = ALL_CONTROLS,
  note,
}: {
  read: ListResponse | undefined;
  /** The table's kind, which keys its stored layout. */
  kind: string;
  /** The page's title in lowercase, which names the search box. */
  page: string;
  controls?: ToolbarControl[];
  /** A line of the read's words that rides in the toolbar's row. */
  note?: ReactNode;
}) {
  const [values, setValues] = useSearchParamList("filter");
  const filterRef = useRef<HTMLDivElement>(null);
  const has = (c: ToolbarControl) => controls.includes(c);
  const filters = read?.controls.filters ?? [];
  const groupBys = read?.controls.group_bys;
  return (
    <div className="flex flex-wrap items-center gap-1.5 px-6 pb-2.5">
      {has("search") && <SearchBox page={page} />}
      {has("filter") && (!read || filters.length > 0) && (
        <>
          <div ref={filterRef} data-toolbar-control="filter">
            <FilterMenu read={read} values={values} setValues={setValues} />
          </div>
          {read && (
            <FilterChips
              read={read}
              values={values}
              setValues={setValues}
              filterRef={filterRef}
            />
          )}
        </>
      )}
      {has("group") && (!groupBys || groupBys.length >= 2) && (
        <div data-toolbar-control="group">
          <GroupMenu read={read} kind={kind} />
        </div>
      )}
      {has("columns") && (
        <div data-toolbar-control="columns">
          <ColumnsMenu read={read} kind={kind} />
        </div>
      )}
      {note && <span className="text-sm text-muted-foreground">{note}</span>}
    </div>
  );
}
