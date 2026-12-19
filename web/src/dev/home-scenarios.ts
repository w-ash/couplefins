/// <reference types="vite/client" />
/**
 * Every scenario of the dev-only fixture route `/dev/home?scenario=<name>`, which
 * `e2e/home-table.fixture.spec.ts` also reads. Add a scenario as one entry here.
 */
import type { ComponentType } from "react";

/**
 * Carried by every page the dev modules draw, so the production build check finds any
 * of them that leaked into the build.
 */
export const DEV_MARKER = "couplefins-dev-fixture-gallery";

/** A fixture project that compares its shots with committed baselines. */
export type BaselineProject = "laptop" | "wide" | "phone";

export interface Scenario {
  /** Loads the component that draws the scenario. It renders without a network. */
  load: () => Promise<ComponentType>;
  /** The projects whose shots must match a baseline; every project saves review shots. */
  baselines: BaselineProject[];
  /** It brings its own router: the real shell at an address of its own. */
  shell?: true;
}

const primitives = () => import("./primitives");
const table = () => import("./home-table");
const records = () => import("./record-scenarios");
const shell = () => import("./home-shell");

/** Each scenario of the real Home pages with its baselines, by its export in PascalCase. */
const SHELL_SCENARIOS: Record<string, BaselineProject[]> = {
  "home-tasks": [],
  "home-tasks-panel": ["laptop", "wide"],
  "home-projects": ["laptop", "wide"],
  "home-decisions": ["laptop"],
  "home-people": ["laptop"],
  "home-places": ["laptop"],
  "home-captures": ["laptop"],
  "home-review": ["laptop"],
  "home-needs-you": ["laptop", "wide"],
  "home-needs-you-empty": ["laptop"],
  "home-chat-open": ["laptop"],
  "record-page-project": ["laptop", "wide"],
  "record-page-project-step-open": ["laptop"],
  "record-page-decision": ["laptop"],
  "phone-tasks": ["phone"],
  "phone-tasks-empty": ["phone"],
  "phone-projects": ["phone"],
  "phone-needs-you": ["phone"],
  "phone-captures": ["phone"],
  "phone-shell-more": ["phone"],
  "phone-record": ["phone"],
  "phone-record-details-open": ["phone"],
  "phone-record-decision": ["phone"],
  "phone-record-project": ["phone"],
};

/** Each record scenario with its baselines; it loads the export of its name in PascalCase. */
const RECORD_SCENARIOS: Record<string, BaselineProject[]> = {
  "tasks-panel-task": ["laptop", "wide", "phone"],
  "tasks-panel-task-done": [],
  "tasks-panel-task-missing": ["laptop"],
  "tasks-panel-long-title": [],
  "tasks-panel-more-open": ["laptop"],
  "tasks-panel-decision-open": ["laptop"],
  "tasks-panel-decision-picked": [],
  "tasks-panel-decision-decided": [],
  "tasks-panel-proposed": [],
  "tasks-panel-project": ["laptop"],
  "tasks-panel-party": [],
  "tasks-panel-place": [],
  "tasks-panel-phase": [],
  "tasks-panel-back": ["laptop"],
  "tasks-panel-history-open": [],
  "tasks-panel-loading": ["laptop"],
  "tasks-panel-error": [],
  "tasks-panel-not-found": ["laptop"],
  "record-page-project-empty": [],
  "record-page-task": [],
  "record-page-party": [],
  "record-page-place": [],
  "record-page-phase": [],
  "record-page-loading": [],
  "record-page-not-found": [],
  "toast-done": ["laptop", "phone"],
  "toast-undone": ["laptop"],
  "toast-changed-since": [],
  "toast-undo-error": [],
  "toast-refused": [],
  "toast-long-title": [],
  "toast-over-panel": ["laptop"],
};

const pascal = (name: string) =>
  name.replace(/(^|-)(\w)/g, (_, __, c: string) => c.toUpperCase());

/** The states the browser draws only on a real focus, hover or press, one scenario each. */
export const STATE_MARKS = [
  "focus-button",
  "focus-link",
  "focus-segmented",
  "focus-done-circle",
  "hover-button",
  "press-button",
] as const;

export type StateMark = (typeof STATE_MARKS)[number];

export const SCENARIOS: Record<string, Scenario> = {
  "primitive-popover-menu": {
    load: () => primitives().then((m) => m.PopoverMenuScenario),
    baselines: ["laptop"],
  },
  "primitive-popover-dialog": {
    load: () => primitives().then((m) => m.PopoverDialogScenario),
    baselines: ["laptop"],
  },
  "primitive-popover-flip": {
    load: () => primitives().then((m) => m.PopoverFlipScenario),
    baselines: ["laptop"],
  },
  "primitive-popover-sheet": {
    load: () => primitives().then((m) => m.PopoverSheetScenario),
    baselines: ["laptop", "phone"],
  },
  "primitive-tooltip": {
    load: () => primitives().then((m) => m.TooltipScenario),
    baselines: ["laptop"],
  },
  "primitive-kbd": {
    load: () => primitives().then((m) => m.KbdScenario),
    baselines: ["laptop"],
  },
  "primitive-segmented": {
    load: () => primitives().then((m) => m.SegmentedScenario),
    baselines: ["laptop"],
  },
  "primitive-done-circle": {
    load: () => primitives().then((m) => m.DoneCircleScenario),
    baselines: ["laptop"],
  },
  "primitive-avatar": {
    load: () => primitives().then((m) => m.AvatarScenario),
    baselines: ["laptop"],
  },
  "primitive-link": {
    load: () => primitives().then((m) => m.LinkScenario),
    baselines: ["laptop"],
  },
  "primitive-button": {
    load: () => primitives().then((m) => m.ButtonScenario),
    baselines: ["laptop"],
  },
  "primitive-progress": {
    load: () => primitives().then((m) => m.ProgressScenario),
    baselines: ["laptop"],
  },
  "primitive-segmented-underline": {
    load: () => primitives().then((m) => m.SegmentedUnderlineScenario),
    baselines: ["laptop", "phone"],
  },
  "primitive-icon-button": {
    load: () => primitives().then((m) => m.IconButtonScenario),
    baselines: ["laptop"],
  },
  "primitive-check-list": {
    load: () => primitives().then((m) => m.CheckListScenario),
    baselines: ["laptop", "phone"],
  },
  "primitive-group-label": {
    load: () => primitives().then((m) => m.GroupLabelScenario),
    baselines: ["laptop"],
  },
  "primitive-empty-retry": {
    load: () => primitives().then((m) => m.EmptyRetryScenario),
    baselines: ["laptop"],
  },
  "primitive-combobox": {
    load: () => primitives().then((m) => m.ComboboxScenario),
    baselines: ["laptop"],
  },
  "tasks-empty": {
    load: () => table().then((m) => m.TableScenario),
    baselines: ["laptop", "wide"],
  },
  "tasks-empty-search": {
    load: () => table().then((m) => m.TableScenario),
    baselines: [],
  },
  "tasks-empty-filter": {
    load: () => table().then((m) => m.TableScenario),
    baselines: [],
  },
  "tasks-loading": {
    load: () => table().then((m) => m.TableScenario),
    baselines: ["laptop"],
  },
  "tasks-error": {
    load: () => table().then((m) => m.TableScenario),
    baselines: ["laptop"],
  },
  "tasks-refetch-error": {
    load: () => table().then((m) => m.TableScenario),
    baselines: [],
  },
  "tasks-loadmore-error": {
    load: () => table().then((m) => m.TableScenario),
    baselines: [],
  },
  "tasks-one": {
    load: () => table().then((m) => m.TableScenario),
    baselines: [],
  },
  "tasks-300": {
    load: () => table().then((m) => m.TableScenario),
    baselines: ["laptop", "wide"],
  },
  "tasks-long-titles": {
    load: () => table().then((m) => m.TableScenario),
    baselines: ["laptop", "wide"],
  },
  "tasks-missing-values": {
    load: () => table().then((m) => m.TableScenario),
    baselines: [],
  },
  "tasks-folded": {
    load: () => table().then((m) => m.TableScenario),
    baselines: ["laptop", "wide"],
  },
  "tasks-open-row": {
    load: () => table().then((m) => m.TableScenario),
    baselines: ["laptop", "wide"],
  },
  "tasks-sorted": {
    load: () => table().then((m) => m.TableScenario),
    baselines: ["laptop", "wide"],
  },
  "tasks-sorted-order-changed": {
    load: () => table().then((m) => m.TableScenario),
    baselines: ["laptop"],
  },
  "tasks-filtered": {
    load: () => table().then((m) => m.TableScenario),
    baselines: [],
  },
  "tasks-comfortable": {
    load: () => table().then((m) => m.TableScenario),
    baselines: ["laptop"],
  },
  "tasks-resized": {
    load: () => table().then((m) => m.TableScenario),
    baselines: [],
  },
  "tasks-grouped-column": {
    load: () => table().then((m) => m.TableScenario),
    baselines: [],
  },
  "tasks-order-changed": {
    load: () => table().then((m) => m.TableScenario),
    baselines: ["laptop", "wide"],
  },
  "tasks-menu-filter": {
    load: () => table().then((m) => m.TableScenario),
    baselines: ["laptop"],
  },
  "tasks-menu-group": {
    load: () => table().then((m) => m.TableScenario),
    baselines: ["laptop"],
  },
  "tasks-menu-columns": {
    load: () => table().then((m) => m.TableScenario),
    baselines: ["laptop"],
  },
  ...Object.fromEntries(
    Object.entries(RECORD_SCENARIOS).map(([name, baselines]) => [
      name,
      {
        load: () =>
          records().then(
            (m) => m[pascal(name) as keyof typeof m] as ComponentType,
          ),
        baselines,
      } satisfies Scenario,
    ]),
  ),
  ...Object.fromEntries(
    Object.entries(SHELL_SCENARIOS).map(([name, baselines]) => [
      name,
      {
        load: () =>
          shell().then(
            (m) => m[pascal(name) as keyof typeof m] as ComponentType,
          ),
        baselines,
        shell: true,
      } satisfies Scenario,
    ]),
  ),
  ...Object.fromEntries(
    STATE_MARKS.map((mark) => [
      `primitive-${mark}`,
      {
        load: () => primitives().then((m) => m.STATE_SCENARIOS[mark]),
        baselines: ["laptop"],
      } satisfies Scenario,
    ]),
  ),
};
