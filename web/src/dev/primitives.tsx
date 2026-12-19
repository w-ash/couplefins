/**
 * Fixture scenarios for the shared primitives: each draws every state of one primitive
 * with invented data. `Opened` popovers open once the page draws, and a controlled
 * `open` holds a tooltip open, for shots.
 */
import {
  ArrowUpDown,
  Columns3,
  Ellipsis,
  Group,
  Inbox,
  Pencil,
  Plus,
  Rows4,
  Trash2,
} from "lucide-react";
import { type ReactNode, useEffect, useId, useRef, useState } from "react";
import type { AvatarTone, Color } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { CheckList, type CheckListOption } from "@/components/CheckList";
import { Combobox } from "@/components/Combobox";
import { ExpandChevron } from "@/components/ExpandChevron";
import { DoneCircle } from "@/components/home/table/DoneCircle";
import {
  GroupLabel,
  groupColorClasses,
} from "@/components/home/table/GroupLabel";
import { TOOLBAR_BUTTON } from "@/components/home/table/TableToolbar";
import { IconButton } from "@/components/IconButton";
import { InlineError } from "@/components/InlineError";
import { Kbd } from "@/components/Kbd";
import { MenuItem, MenuLabel, MenuSeparator } from "@/components/MenuItem";
import { InlineLoading, PageEmpty, PageError } from "@/components/PageStates";
import { PersonAvatar } from "@/components/PersonAvatar";
import { ProgressBar } from "@/components/ProgressBar";
import { ResponsivePopover } from "@/components/ResponsivePopover";
import { SegmentedControl } from "@/components/SegmentedControl";
import { Tooltip } from "@/components/Tooltip";
import { useIsMobile } from "@/hooks/useIsMobile";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import { homeLinkClass, textLinkClass } from "@/lib/input-styles";
import { DEV_MARKER, STATE_MARKS, type StateMark } from "./home-scenarios";
import { useOnMount } from "./record-fixtures";

function ScenarioPage({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <main
      data-gallery={DEV_MARKER}
      className="min-h-screen bg-background p-4 text-foreground md:p-8"
    >
      <h1 className="mb-6 text-2xl font-semibold">{title}</h1>
      <div className="flex flex-wrap items-start gap-x-12 gap-y-8">
        {children}
      </div>
    </main>
  );
}

/** One labelled state of a primitive. */
function State({
  label,
  className,
  children,
}: {
  label: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <section>
      <h2 className="mb-2 text-xs font-medium text-muted-foreground">
        {label}
      </h2>
      <div className={cn("flex flex-wrap items-center gap-3", className)}>
        {children}
      </div>
    </section>
  );
}

/**
 * Holds popovers that open once the page has drawn, as a press on each trigger opens
 * it: on a laptop, and on a phone too with `phone`.
 */
function Opened({
  phone = false,
  children,
}: {
  phone?: boolean;
  children: ReactNode;
}) {
  const isMobile = useIsMobile();
  return (
    <div data-shot-open={phone || !isMobile || undefined} className="contents">
      {children}
    </div>
  );
}

/** Opens the page's `Opened` popovers, by their triggers. */
function useOpenTriggers() {
  return useOnMount(() => {
    for (const trigger of document.querySelectorAll<HTMLElement>(
      "[data-shot-open] [aria-haspopup]",
    )) {
      trigger.click();
    }
  });
}

const GROUP_BYS = ["Project", "Status", "Who", "Due date"];

const LONG_TITLE =
  "Replace the whole north fence with cedar boards and a gate that latches from both sides";

/** A Group menu: a section label, radio items with the current one checked, then actions. */
function GroupMenu() {
  const [group, setGroup] = useState("Project");
  return (
    <ResponsivePopover
      role="menu"
      title="Group"
      triggerClassName={TOOLBAR_BUTTON}
      trigger={
        <>
          <Group className="size-4" aria-hidden />
          Group: {group}
        </>
      }
    >
      {() => (
        <>
          <MenuLabel>Group by</MenuLabel>
          {GROUP_BYS.map((choice) => (
            <MenuItem
              key={choice}
              checked={choice === group}
              onSelect={() => setGroup(choice)}
            >
              {choice}
            </MenuItem>
          ))}
          <MenuSeparator />
          <MenuItem onSelect={() => {}}>Fold all groups</MenuItem>
          <MenuItem onSelect={() => {}}>Unfold all groups</MenuItem>
        </>
      )}
    </ResponsivePopover>
  );
}

export function PopoverMenuScenario() {
  const opening = useOpenTriggers();
  return (
    <ScenarioPage title="Popover: menus">
      {opening}
      <State label="Row menu: a disabled item, the pointer on Open">
        <Opened>
          <ResponsivePopover
            role="menu"
            title="Actions for Fix the gate"
            triggerLabel="Actions for Fix the gate"
            triggerClassName={TOOLBAR_BUTTON}
            trigger={<Ellipsis className="size-4" aria-hidden />}
          >
            {() => (
              <>
                <MenuItem onSelect={() => {}}>
                  <span data-shot-hover>Open</span>
                </MenuItem>
                <MenuItem onSelect={() => {}}>Open the page</MenuItem>
                <MenuSeparator />
                <MenuItem onSelect={() => {}} disabled>
                  Move up
                </MenuItem>
                <MenuItem onSelect={() => {}}>Move down</MenuItem>
              </>
            )}
          </ResponsivePopover>
        </Opened>
      </State>
      {/* As wide as its menu, so the next menu starts clear of it. */}
      <State label="Density: radio items" className="w-56">
        <Opened>
          <ResponsivePopover
            role="menu"
            title="Row height"
            triggerLabel="Row height: Compact"
            triggerClassName="inline-flex size-8 items-center justify-center rounded-lg text-muted-foreground hover:bg-muted hover:text-foreground aria-expanded:bg-muted aria-expanded:text-foreground"
            trigger={<Rows4 className="size-4" aria-hidden />}
          >
            {() => (
              <>
                <MenuItem checked onSelect={() => {}}>
                  Compact
                </MenuItem>
                <MenuItem checked={false} onSelect={() => {}}>
                  Comfortable
                </MenuItem>
              </>
            )}
          </ResponsivePopover>
        </Opened>
      </State>
      <State label="Group: radio items and actions on one label column">
        <Opened>
          <GroupMenu />
        </Opened>
      </State>
      <State label="A long label, cut at 320 px with its full words in a title">
        <Opened>
          <ResponsivePopover
            role="menu"
            title="Move to project"
            triggerClassName={TOOLBAR_BUTTON}
            trigger="Move to"
          >
            {() => (
              <>
                <MenuItem onSelect={() => {}}>Garden</MenuItem>
                <MenuItem onSelect={() => {}}>{LONG_TITLE}</MenuItem>
              </>
            )}
          </ResponsivePopover>
        </Opened>
      </State>
    </ScenarioPage>
  );
}

export function PopoverDialogScenario() {
  const opening = useOpenTriggers();
  const nameRef = useRef<HTMLInputElement>(null);
  return (
    <ScenarioPage title="Popover: dialogs">
      {opening}
      <State
        label="Its trigger inside a clipping box"
        className="w-full md:w-96"
      >
        <div className="flex h-9 w-56 items-center overflow-hidden rounded-lg border border-border bg-card px-2">
          <Opened>
            <ResponsivePopover
              title="Change the date"
              popoverClassName="w-72 p-3"
              triggerClassName="h-7 truncate rounded-md px-1 text-sm focus-visible:-outline-offset-2"
              trigger="Due Dec 22"
            >
              {() => (
                <div className="space-y-2 text-sm">
                  <p className="font-medium">Move Fix the gate</p>
                  <p className="text-muted-foreground">
                    Drawn outside its trigger's clipping box.
                  </p>
                </div>
              )}
            </ResponsivePopover>
          </Opened>
        </div>
      </State>
      <State label="Focus on its initial field">
        <Opened phone>
          <ResponsivePopover
            title="Rename the view"
            initialFocus={nameRef}
            triggerClassName={TOOLBAR_BUTTON}
            trigger={
              <>
                <Columns3 className="size-4" aria-hidden />
                Columns
              </>
            }
            popoverClassName="w-72 p-3"
          >
            {(close) => (
              <div className="space-y-3">
                <label className="block space-y-1.5 text-sm">
                  <span className="font-medium">Name</span>
                  <input
                    ref={nameRef}
                    defaultValue="Garden work"
                    className="block h-8 w-full rounded-lg border border-input bg-card px-2.5 text-sm"
                  />
                </label>
                <div className="flex justify-end gap-2">
                  <Button variant="secondary" size="compact" onClick={close}>
                    Cancel
                  </Button>
                  <Button size="compact" onClick={close}>
                    Rename the view
                  </Button>
                </div>
              </div>
            )}
          </ResponsivePopover>
        </Opened>
      </State>
    </ScenarioPage>
  );
}

export function PopoverFlipScenario() {
  const opening = useOpenTriggers();
  return (
    <ScenarioPage title="Popover: flipping at the viewport's edges">
      {opening}
      <p className="max-w-md text-sm text-muted-foreground">
        The trigger at the bottom opens below by default and flips above. The
        trigger at the right lines up with its start by default and flips to its
        end.
      </p>
      <div className="fixed bottom-6 left-8">
        <Opened>
          <GroupMenu />
        </Opened>
      </div>
      <div className="fixed top-24 right-8 hidden md:block">
        <Opened>
          <ResponsivePopover
            role="menu"
            title="Sort"
            triggerClassName={TOOLBAR_BUTTON}
            trigger={
              <>
                <ArrowUpDown className="size-4" aria-hidden />
                Sort: Order
              </>
            }
          >
            {() => (
              <>
                <MenuItem checked onSelect={() => {}}>
                  Order
                </MenuItem>
                <MenuItem checked={false} onSelect={() => {}}>
                  Due date
                </MenuItem>
                <MenuItem checked={false} onSelect={() => {}}>
                  Title
                </MenuItem>
              </>
            )}
          </ResponsivePopover>
        </Opened>
      </div>
    </ScenarioPage>
  );
}

/** On a laptop the Group menu as a popover; on a phone the same menu as a bottom sheet. */
export function PopoverSheetScenario() {
  const opening = useOpenTriggers();
  return (
    <ScenarioPage title="Popover: a menu, as a sheet on a phone">
      {opening}
      <Opened phone>
        <GroupMenu />
      </Opened>
    </ScenarioPage>
  );
}

/** Room around a trigger for its tooltip. */
const TOOLTIP_BOX = "h-44 w-72 justify-center";

export function TooltipScenario() {
  const isMobile = useIsMobile();
  return (
    <ScenarioPage title="Tooltip">
      <State label="Top, describing a control" className={TOOLTIP_BOX}>
        <Tooltip open content="Hide the details">
          <button type="button" className={TOOLBAR_BUTTON}>
            Details
          </button>
        </Tooltip>
      </State>
      <State label="Bottom, with keys" className={TOOLTIP_BOX}>
        <Tooltip
          open
          side="bottom"
          content={
            <span className="inline-flex items-center gap-1">
              Search this table <Kbd>/</Kbd>
            </span>
          }
        >
          <button type="button" className={TOOLBAR_BUTTON}>
            Search
          </button>
        </Tooltip>
      </State>
      <State label="Right, naming an icon-only control" className={TOOLTIP_BOX}>
        <Tooltip open side="right" names content="Row height: Compact">
          <button
            type="button"
            className="inline-flex size-8 items-center justify-center rounded-lg text-muted-foreground hover:bg-muted"
          >
            <Rows4 className="size-4" aria-hidden />
          </button>
        </Tooltip>
      </State>
      <State label="Long words, wrapped at 256 px" className={TOOLTIP_BOX}>
        <Tooltip open content={LONG_TITLE}>
          <button type="button" className={TOOLBAR_BUTTON}>
            Fence
          </button>
        </Tooltip>
      </State>
      {!isMobile && (
        <div className="fixed right-4 bottom-24">
          <Tooltip open side="right" content="Flipped to the left at the edge">
            <button type="button" className={TOOLBAR_BUTTON}>
              Edge
            </button>
          </Tooltip>
        </div>
      )}
    </ScenarioPage>
  );
}

export function KbdScenario() {
  return (
    <ScenarioPage title="Kbd">
      <State label="Keys">
        <Kbd>/</Kbd>
        <Kbd>?</Kbd>
        <Kbd>Enter</Kbd>
        <Kbd>Esc</Kbd>
        <Kbd>⌘ Z</Kbd>
        <Kbd>Ctrl Z</Kbd>
        <Kbd>⌥ ↑</Kbd>
      </State>
      <State label="In a search field">
        <label className="flex h-8 w-60 items-center gap-1.5 rounded-lg border border-input bg-card px-2.5">
          <input
            aria-label="Search this table"
            placeholder="Search tasks"
            className="flex-1 bg-transparent text-sm text-foreground outline-none placeholder:text-muted-foreground"
          />
          <Kbd>/</Kbd>
        </label>
      </State>
      <State label="In running text">
        <p className="text-sm">
          Press <Kbd inline>⌘ Z</Kbd> to undo.
        </p>
      </State>
    </ScenarioPage>
  );
}

const VIEWS = [
  { value: "open", label: "Open", count: 24 },
  { value: "mine", label: "Mine", count: 9 },
  { value: "soon", label: "Soon", count: 3 },
  { value: "done", label: "Done", count: "99+" },
] as const;

type View = (typeof VIEWS)[number]["value"];

function Views({
  counts = true,
  ...props
}: {
  counts?: boolean;
  size?: "sm" | "default";
  shape?: "rounded" | "pill";
  variant?: "fill" | "underline";
}) {
  const [view, setView] = useState<View>("open");
  return (
    <SegmentedControl
      label="Views"
      options={VIEWS.map((v) => (counts ? v : { ...v, count: undefined }))}
      value={view}
      onChange={setView}
      {...props}
    />
  );
}

export function SegmentedScenario() {
  return (
    <ScenarioPage title="SegmentedControl: the count slot">
      <State label="View tabs, default size">
        <Views />
      </State>
      <State label="Small">
        <Views size="sm" />
      </State>
      <State label="Pill">
        <Views shape="pill" />
      </State>
      <State label="No counts">
        <Views counts={false} />
      </State>
    </ScenarioPage>
  );
}

/** The toggles a task's circle is sent, open and done. */
const CIRCLE_DONE = { label: "Mark done", run: () => {} };
const CIRCLE_REOPEN = { label: "Reopen", run: () => {} };

function circleRow(size: 18 | 24, hit: "slot" | "touch", hover = false) {
  return (
    <>
      <span data-shot-hover={hover || undefined}>
        <DoneCircle
          size={size}
          hit={hit}
          done={false}
          title="Fix the gate"
          toggle={CIRCLE_DONE}
        />
      </span>
      <DoneCircle
        size={size}
        hit={hit}
        done
        title="Fix the gate"
        toggle={CIRCLE_REOPEN}
      />
      <DoneCircle
        size={size}
        hit={hit}
        done
        pending
        title="Fix the gate"
        toggle={CIRCLE_REOPEN}
      />
      <DoneCircle size={size} hit={hit} done={false} title="Fix the gate" />
    </>
  );
}

export function DoneCircleScenario() {
  return (
    <ScenarioPage title="DoneCircle: open (hovered first), done, saving, not completable">
      <State label="18 in a 24 slot (table)">
        {circleRow(18, "slot", true)}
      </State>
      <State label="24 in a 28 slot (panel, page)">
        {circleRow(24, "slot")}
      </State>
      <State label="24 in a 44 touch target (phone)">
        {circleRow(24, "touch")}
      </State>
      <State label="Hit areas outlined">
        {(
          [
            [18, "slot"],
            [24, "slot"],
            [24, "touch"],
          ] as const
        ).map(([size, hit]) => (
          <span
            key={`${size}-${hit}`}
            className="inline-flex outline-1 outline-border outline-dashed"
          >
            <DoneCircle
              size={size}
              hit={hit}
              done={false}
              title={`Hit area ${size} ${hit}`}
              toggle={CIRCLE_DONE}
            />
          </span>
        ))}
      </State>
    </ScenarioPage>
  );
}

const SIZES = ["xs", "sm", "md", "lg", "xl"] as const;
const TONES: [AvatarTone, string][] = [
  ["person_0", "A"],
  ["person_1", "B"],
  ["both", "A+B"],
  ["firm", "SR"],
  ["place", "GA"],
  ["agent", "AG"],
];

export function AvatarScenario() {
  return (
    <ScenarioPage title="PersonAvatar: sizes and the server's tones">
      <State label="Alice and Bob by index, xs 22 to xl 48">
        {SIZES.map((size) => (
          <span key={size} className="flex items-center gap-1">
            <PersonAvatar name="Alice" index={0} size={size} />
            <PersonAvatar name="Bob" index={1} size={size} />
          </span>
        ))}
      </State>
      {(["xs", "sm", "md"] as const).map((size) => (
        <State
          key={size}
          label={`Server tones at ${size}: Alice, Bob, both, a firm, a place, an agent`}
        >
          {TONES.map(([tone, initials]) => (
            <PersonAvatar key={tone} avatar={{ initials, tone }} size={size} />
          ))}
        </State>
      ))}
      <State label="In a cell">
        <span className="flex items-center gap-1.5 text-sm">
          <PersonAvatar avatar={{ initials: "SR", tone: "firm" }} size="xs" />
          <a href="#firm" tabIndex={-1} className={homeLinkClass}>
            Summit Roofing
          </a>
        </span>
      </State>
    </ScenarioPage>
  );
}

export function LinkScenario() {
  return (
    <ScenarioPage title="The Home link class">
      <State label="At rest, hovered, and Money's link for contrast">
        <a href="#gate" className={cn(homeLinkClass, "text-sm")}>
          Fix the gate
        </a>
        <a
          href="#roof"
          data-shot-hover
          className={cn(homeLinkClass, "text-sm")}
        >
          Replace the roof
        </a>
        <a href="#money" className={cn(textLinkClass, "text-sm")}>
          See the settlement
        </a>
      </State>
      <State label="In a sentence">
        <p className="max-w-md text-sm">
          Waits on{" "}
          <a href="#firm" className={homeLinkClass}>
            Summit Roofing
          </a>{" "}
          in{" "}
          <a href="#place" className={homeLinkClass}>
            the garage
          </a>
          .
        </p>
      </State>
    </ScenarioPage>
  );
}

export function ButtonScenario() {
  return (
    <ScenarioPage title="Button: the compact size">
      <State label="Compact: primary, secondary, disabled, saving">
        <Button size="compact" icon={<Plus className="size-4" />}>
          Add a task
        </Button>
        <Button
          variant="secondary"
          size="compact"
          icon={<Ellipsis className="size-4" />}
        >
          More
        </Button>
        <Button size="compact" disabled>
          Add a task
        </Button>
        <Button size="compact" loading loadingText="Saving the task">
          Save the task
        </Button>
      </State>
      <State label="Beside the small and default sizes">
        <Button size="compact">Compact</Button>
        <Button size="sm">Small</Button>
        <Button>Default</Button>
      </State>
    </ScenarioPage>
  );
}

export function ProgressScenario() {
  return (
    <ScenarioPage title="ProgressBar: the small size">
      <State label="Small, in a cell" className="w-72 flex-col items-stretch">
        {(
          [
            [0, "0 of 6"],
            [35, "2 of 6"],
            [100, "6 of 6"],
          ] as const
        ).map(([pct, words]) => (
          <div key={pct} className="flex items-center gap-2">
            <div aria-hidden className="flex-1">
              <ProgressBar size="sm" pct={pct} />
            </div>
            <span className="shrink-0 text-xs tabular-nums text-muted-foreground">
              {words}
            </span>
          </div>
        ))}
      </State>
      <State
        label="Default, for contrast"
        className="w-72 flex-col items-stretch"
      >
        <ProgressBar pct={60} showLabel />
      </State>
    </ScenarioPage>
  );
}

export function SegmentedUnderlineScenario() {
  return (
    <ScenarioPage title="Underline strip">
      <State label="Counts" className="w-full">
        <div className="w-full max-w-md">
          <Views variant="underline" />
        </div>
      </State>
      <State label="Scrolls" className="w-60">
        <div className="w-60">
          <Views variant="underline" />
        </div>
      </State>
      <State label="No counts">
        <Views variant="underline" counts={false} />
      </State>
    </ScenarioPage>
  );
}

/** Room around a control for its tooltip. */
const ICON_ROW = "h-24 items-end";

export function IconButtonScenario() {
  return (
    <ScenarioPage title="IconButton">
      <State label="Focused" className={ICON_ROW}>
        <span data-shot-focus>
          <IconButton label="Rename the view" icon={Pencil} />
        </span>
        <IconButton label="Delete the view" icon={Trash2} tone="destructive" />
        <IconButton label="Saving" icon={Pencil} pending />
        <IconButton label="Rename the view" icon={Pencil} disabled />
      </State>
    </ScenarioPage>
  );
}

const OWNERS: CheckListOption[] = [
  { value: "alice", label: "Alice", count: 7 },
  { value: "bob", label: "Bob", count: 4 },
  { value: "both", label: "Either of us", count: 2 },
  { value: "summit", label: "Summit Roofing", count: 1 },
];

const COLUMNS: CheckListOption[] = [
  { value: "title", label: "Title", disabled: true },
  { value: "due", label: "Due" },
  { value: "place", label: "Place", note: W["columns.no_room"] },
  { value: "project", label: "Project", note: W["columns.grouped"] },
  { value: "waits", label: "Waits on" },
];

const PLACES: CheckListOption[] = [
  "Attic",
  "Back porch",
  "Basement",
  "Driveway",
  "Front yard",
  "Garage",
  "Garden",
  "Guest room",
  "Kitchen",
  "Laundry",
].map((label, i) => ({ value: label, label, count: (i * 3) % 7 }));

function CheckBox({
  title,
  options,
  initial,
  empty = W["filter.none"],
}: {
  title: string;
  options: CheckListOption[];
  initial: string[];
  empty?: string;
}) {
  const id = useId();
  const [checked, setChecked] = useState(initial);
  return (
    <div className="w-72 rounded-lg border border-border bg-popover p-1 shadow-lg dark:border-input">
      <h3
        id={id}
        className="px-2 pt-2 pb-1 text-xs font-medium text-muted-foreground"
      >
        {title}
      </h3>
      <CheckList
        labelledBy={id}
        options={options}
        checked={checked}
        onToggle={(value) =>
          setChecked((prev) =>
            prev.includes(value)
              ? prev.filter((v) => v !== value)
              : [...prev, value],
          )
        }
        empty={empty}
      />
    </div>
  );
}

export function CheckListScenario() {
  return (
    <ScenarioPage title="CheckList">
      <State label="Counts">
        <span data-shot-focus>
          <CheckBox title="Owner" options={OWNERS} initial={["bob"]} />
        </span>
      </State>
      <State label="Notes">
        <CheckBox
          title="Columns"
          options={COLUMNS}
          initial={["title", "due", "place"]}
        />
      </State>
      <State label="Search">
        <CheckBox title="Place" options={PLACES} initial={["Garage"]} />
      </State>
      <State label="Empty">
        <CheckBox title="Phase" options={[]} initial={[]} />
      </State>
    </ScenarioPage>
  );
}

const GROUP_COLORS: Color[] = [
  ...Array.from({ length: 12 }, (_, i) => `chart-${i}` as Color),
  "primary",
  "warning",
  "destructive",
  "neutral",
];

/** A level-1 group header as the table draws it: a fold button, the label, meta. */
function GroupHead({
  label,
  count,
  color,
  isNow,
  meta,
  open = true,
}: {
  label: string;
  count: number;
  color: Color;
  isNow?: boolean;
  meta?: string;
  open?: boolean;
}) {
  return (
    <div
      className={cn(
        "flex w-full items-center gap-2.5 border-b-2 bg-background px-1 pt-4.5 pb-2",
        groupColorClasses(color).border,
      )}
    >
      <GroupLabel
        label={label}
        count={count}
        color={color}
        isNow={isNow}
        renderName={(name) => (
          <button
            type="button"
            aria-expanded={open}
            className="flex min-w-0 items-center gap-2 rounded-md"
          >
            <ExpandChevron expanded={open} />
            {name}
          </button>
        )}
      />
      {meta && (
        <span
          title={meta}
          className="min-w-0 truncate text-sm text-muted-foreground"
        >
          {meta}
        </span>
      )}
    </div>
  );
}

export function GroupLabelScenario() {
  return (
    <ScenarioPage title="GroupLabel">
      <State
        label="Headers"
        className="w-full max-w-2xl flex-col items-stretch"
      >
        <GroupHead label="Garden" count={12} color="chart-4" meta="Spring" />
        <GroupHead label="This week" count={3} color="primary" isNow />
        <GroupHead label="Waiting" count={0} color="warning" open={false} />
        <GroupHead
          label={LONG_TITLE}
          count={128}
          color="chart-8"
          meta="Outside"
        />
      </State>
      <State
        label="Colors"
        className="grid grid-cols-2 gap-x-8 gap-y-2 md:grid-cols-4"
      >
        {GROUP_COLORS.map((color) => (
          <GroupLabel key={color} label={color} count={1} color={color} />
        ))}
      </State>
      <State label="Chevrons">
        <ExpandChevron expanded={false} />
        <ExpandChevron expanded />
      </State>
    </ScenarioPage>
  );
}

export function EmptyRetryScenario() {
  return (
    <ScenarioPage title="Empty and error">
      <State label="Default" className="w-80 justify-center">
        <PageEmpty
          icon={<Inbox />}
          heading="No open tasks"
          action={
            <Button
              size="compact"
              icon={<Plus className="size-4" />}
              aria-label={W["shell.add_name"]("task")}
            >
              {W["shell.add"]}
            </Button>
          }
        />
      </State>
      <State label="Compact" className="w-80 justify-center">
        <PageEmpty
          size="compact"
          icon={<Inbox />}
          heading={W["edit.no_match"]}
          action={<Button variant="quiet">{W["state.clear_search"]}</Button>}
        />
      </State>
      <State label="InlineError">
        <div className="rounded-lg border border-border bg-card px-3 py-1">
          <InlineError onRetry={() => {}}>{W["state.error"]}</InlineError>
        </div>
      </State>
      <State label="Loading">
        <InlineLoading label={W["state.loading_name"]} quiet />
      </State>
      <State label="PageError" className="w-80">
        <PageError
          error={null}
          fallback={W["state.error"]}
          onRetry={() => {}}
        />
      </State>
    </ScenarioPage>
  );
}

const PROJECTS = [
  { value: "garden", label: "Garden" },
  { value: "garage", label: "Garage shelves" },
  { value: "gate", label: "Fix the gate" },
  { value: "roof", label: "Roof" },
];

/** Focuses the field and moves the highlight down, as a person at the keyboard does. */
export function ComboboxScenario() {
  const box = useRef<HTMLDivElement>(null);
  const [value, setValue] = useState<string | string[]>("");
  useEffect(() => {
    const input = box.current?.querySelector("input");
    if (!input) return;
    input.focus();
    input.dispatchEvent(
      new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true }),
    );
  }, []);
  return (
    <ScenarioPage title="Combobox">
      <State label="Highlight" className="h-64 w-72 items-start">
        <div ref={box} className="w-72">
          <Combobox
            mode="single"
            options={PROJECTS}
            value={value}
            onChange={setValue}
            placeholder="Choose a project"
          />
        </div>
      </State>
    </ScenarioPage>
  );
}

const NAMES: Record<string, string> = {
  button: "compact button",
  link: "Home link",
  segmented: "view tabs",
  "done-circle": "done circle",
};

/**
 * A row of controls, one of them marked for the shot to focus, hover or press, so each
 * of those states is drawn by the browser itself.
 */
function StatesScenario({ mark }: { mark: StateMark }) {
  const [how, what] = mark.split(/-(.+)/) as [string, string];
  const marked = (name: string) =>
    name === what ? { [`data-shot-${how}`]: true } : {};
  return (
    <ScenarioPage title={`States: ${how} on the ${NAMES[what]}`}>
      <State label="Compact button">
        <span {...marked("button")}>
          <Button size="compact" icon={<Plus className="size-4" />}>
            Add a task
          </Button>
        </span>
      </State>
      <State label="Home link">
        <span {...marked("link")} className="text-sm">
          <a href="#firm" className={homeLinkClass}>
            Summit Roofing
          </a>
        </span>
      </State>
      <State label="View tabs">
        <span {...marked("segmented")}>
          <Views />
        </span>
      </State>
      <State label="Done circle">
        <span {...marked("done-circle")}>
          <DoneCircle
            size={18}
            done={false}
            title="Fix the gate"
            toggle={CIRCLE_DONE}
          />
        </span>
      </State>
    </ScenarioPage>
  );
}

/** One states scenario per mark. */
export const STATE_SCENARIOS = Object.fromEntries(
  STATE_MARKS.map((mark) => [mark, () => <StatesScenario mark={mark} />]),
) as Record<StateMark, () => ReactNode>;
