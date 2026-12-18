/**
 * Fixture scenarios for the shared primitives: each draws every state of one primitive
 * with invented data. Controlled `open` props hold popovers and tooltips open for shots.
 */
import {
  ArrowUpDown,
  Columns3,
  Ellipsis,
  Group,
  Plus,
  Rows4,
} from "lucide-react";
import { type ReactNode, useRef, useState } from "react";
import { Button } from "@/components/Button";
import { DoneCircle } from "@/components/home/table/DoneCircle";
import { Kbd } from "@/components/Kbd";
import { MenuItem, MenuLabel, MenuSeparator } from "@/components/MenuItem";
import { type AvatarTone, PersonAvatar } from "@/components/PersonAvatar";
import { ProgressBar } from "@/components/ProgressBar";
import { ResponsivePopover } from "@/components/ResponsivePopover";
import { SegmentedControl } from "@/components/SegmentedControl";
import { Tooltip } from "@/components/Tooltip";
import { useIsMobile } from "@/hooks/useIsMobile";
import { cn } from "@/lib/cn";
import { homeLinkClass, textLinkClass } from "@/lib/input-styles";
import { DEV_MARKER, STATE_MARKS, type StateMark } from "./home-scenarios";

/** The toolbar button look of the Home table, for triggers in these scenarios. */
const TOOLBAR_BUTTON =
  "inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-sm font-medium text-muted-foreground hover:bg-muted hover:text-foreground aria-expanded:bg-muted aria-expanded:text-foreground";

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

const GROUP_BYS = ["Project", "Status", "Who", "Due date"];

const LONG_TITLE =
  "Replace the whole north fence with cedar boards and a gate that latches from both sides";

/** A Group menu: a section label, radio items with the current one checked, then actions. */
function GroupMenu({ open = true }: { open?: boolean }) {
  const [group, setGroup] = useState("Project");
  return (
    <ResponsivePopover
      role="menu"
      open={open}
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
  const isMobile = useIsMobile();
  return (
    <ScenarioPage title="Popover: menus">
      <State label="Row menu: shortcuts, a disabled item with its reason, the pointer on Open">
        <ResponsivePopover
          role="menu"
          open={!isMobile}
          title="Actions for Fix the gate"
          triggerLabel="Actions for Fix the gate"
          triggerClassName={TOOLBAR_BUTTON}
          trigger={<Ellipsis className="size-4" aria-hidden />}
        >
          {() => (
            <>
              <MenuItem onSelect={() => {}} detail={<Kbd>Enter</Kbd>}>
                <span data-shot-hover>Open</span>
              </MenuItem>
              <MenuItem onSelect={() => {}} detail={<Kbd>⌘ Enter</Kbd>}>
                Open the page
              </MenuItem>
              <MenuSeparator />
              <MenuItem
                onSelect={() => {}}
                disabled
                description="Already first in Garden"
                detail={<Kbd>⌥ ↑</Kbd>}
              >
                Move up
              </MenuItem>
              <MenuItem onSelect={() => {}} detail={<Kbd>⌥ ↓</Kbd>}>
                Move down
              </MenuItem>
            </>
          )}
        </ResponsivePopover>
      </State>
      <State label="Density: radio items with sub-text">
        <ResponsivePopover
          role="menu"
          open={!isMobile}
          title="Row height"
          triggerLabel="Row height: Compact"
          triggerClassName="inline-flex size-8 items-center justify-center rounded-lg text-muted-foreground hover:bg-muted hover:text-foreground aria-expanded:bg-muted aria-expanded:text-foreground"
          trigger={<Rows4 className="size-4" aria-hidden />}
        >
          {() => (
            <>
              <MenuItem checked onSelect={() => {}} detail="36 px rows">
                Compact
              </MenuItem>
              <MenuItem checked={false} onSelect={() => {}} detail="44 px rows">
                Comfortable
              </MenuItem>
            </>
          )}
        </ResponsivePopover>
      </State>
      <State label="Group: radio items and actions on one label column">
        <GroupMenu />
      </State>
      <State label="A long label, cut at 320 px with its full words in a title">
        <ResponsivePopover
          role="menu"
          open={!isMobile}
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
      </State>
    </ScenarioPage>
  );
}

export function PopoverDialogScenario() {
  const isMobile = useIsMobile();
  const cellRef = useRef<HTMLButtonElement>(null);
  const nameRef = useRef<HTMLInputElement>(null);
  return (
    <ScenarioPage title="Popover: dialogs">
      <State
        label="Anchored to a cell inside a clipping box"
        className="w-full md:w-96"
      >
        <div className="flex h-9 w-56 items-center overflow-hidden rounded-lg border border-border bg-card px-2">
          <button
            ref={cellRef}
            type="button"
            aria-haspopup="dialog"
            aria-expanded={!isMobile}
            className="h-7 truncate rounded-md px-1 text-sm focus-visible:-outline-offset-2"
          >
            Due Dec 22
          </button>
        </div>
        <ResponsivePopover
          anchor={cellRef}
          open={!isMobile}
          title="Change the date"
          popoverClassName="w-72 p-3"
        >
          {() => (
            <div className="space-y-2 text-sm">
              <p className="font-medium">Move Fix the gate</p>
              <p className="text-muted-foreground">
                Anchored to the cell's own button, drawn outside its clipping
                box.
              </p>
            </div>
          )}
        </ResponsivePopover>
      </State>
      <State label="Built-in trigger, focus on its initial field">
        <ResponsivePopover
          open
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
      </State>
    </ScenarioPage>
  );
}

export function PopoverFlipScenario() {
  const isMobile = useIsMobile();
  return (
    <ScenarioPage title="Popover: flipping at the viewport's edges">
      <p className="max-w-md text-sm text-muted-foreground">
        The trigger at the bottom opens below by default and flips above. The
        trigger at the right lines up with its start by default and flips to its
        end.
      </p>
      <div className="fixed bottom-6 left-8">
        <GroupMenu open={!isMobile} />
      </div>
      <div className="fixed top-24 right-8 hidden md:block">
        <ResponsivePopover
          role="menu"
          open={!isMobile}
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
      </div>
    </ScenarioPage>
  );
}

/** On a laptop the Group menu as a popover; on a phone the same menu as a bottom sheet. */
export function PopoverSheetScenario() {
  return (
    <ScenarioPage title="Popover: a menu, as a sheet on a phone">
      <GroupMenu />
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

function circleRow(size: 18 | 24, hit: "slot" | "touch", hover = false) {
  return (
    <>
      <span data-shot-hover={hover || undefined}>
        <DoneCircle
          size={size}
          hit={hit}
          done={false}
          title="Fix the gate"
          onToggle={() => {}}
        />
      </span>
      <DoneCircle
        size={size}
        hit={hit}
        done
        title="Fix the gate"
        onToggle={() => {}}
      />
      <DoneCircle
        size={size}
        hit={hit}
        done
        pending
        title="Fix the gate"
        onToggle={() => {}}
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
              onToggle={() => {}}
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
            onToggle={() => {}}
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
