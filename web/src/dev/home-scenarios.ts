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

/** Each primitive's scenario with its baselines; it loads its name, less `primitive-`, as `<PascalCase>Scenario`. */
const PRIMITIVE_SCENARIOS: Record<string, BaselineProject[]> = {
  "primitive-popover-menu": ["laptop"],
  "primitive-popover-dialog": ["laptop"],
  "primitive-popover-flip": ["laptop"],
  "primitive-popover-sheet": ["laptop", "phone"],
  "primitive-tooltip": ["laptop"],
  "primitive-kbd": ["laptop"],
  "primitive-segmented": ["laptop"],
  "primitive-done-circle": ["laptop"],
  "primitive-avatar": ["laptop"],
  "primitive-link": ["laptop"],
  "primitive-button": ["laptop"],
  "primitive-progress": ["laptop"],
  "primitive-segmented-underline": ["laptop", "phone"],
  "primitive-icon-button": ["laptop"],
  "primitive-check-list": ["laptop", "phone"],
  "primitive-group-label": ["laptop"],
  "primitive-empty-retry": ["laptop"],
  "primitive-combobox": ["laptop"],
};

/** Each scenario of the table's fixture page with its baselines. */
const TABLE_SCENARIOS: Record<string, BaselineProject[]> = {
  "tasks-empty": ["laptop", "wide"],
  "tasks-empty-search": [],
  "tasks-empty-filter": [],
  "tasks-loading": ["laptop"],
  "tasks-error": ["laptop"],
  "tasks-refetch-error": [],
  "tasks-loadmore-error": [],
  "tasks-one": [],
  "tasks-300": ["laptop", "wide"],
  "tasks-long-titles": ["laptop", "wide"],
  "tasks-missing-values": [],
  "tasks-folded": ["laptop", "wide"],
  "tasks-open-row": ["laptop", "wide"],
  "tasks-sorted": ["laptop", "wide"],
  "tasks-sorted-order-changed": ["laptop"],
  "tasks-filtered": [],
  "tasks-comfortable": ["laptop"],
  "tasks-resized": [],
  "tasks-grouped-column": [],
  "tasks-order-changed": ["laptop", "wide"],
  "tasks-menu-filter": ["laptop"],
  "tasks-menu-group": ["laptop"],
  "tasks-menu-columns": ["laptop"],
};

/** Each scenario of the real Home pages with its baselines; it loads its name in PascalCase. */
const SHELL_SCENARIOS: Record<string, BaselineProject[]> = {
  "home-tasks": [],
  "home-tasks-panel": ["laptop", "wide"],
  "home-projects": ["laptop", "wide"],
  "projects-expanded": ["laptop", "wide"],
  "projects-sorted": ["laptop"],
  "projects-menu": ["laptop"],
  "projects-move-to": ["laptop"],
  "projects-toast-move": ["laptop"],
  "home-decisions": ["laptop"],
  "home-people": ["laptop"],
  "home-places": ["laptop"],
  "home-captures": ["laptop"],
  "home-review": ["laptop"],
  "home-needs-you": ["laptop", "wide"],
  "home-needs-you-empty": ["laptop"],
  "home-chat-open": ["laptop"],
  "edit-status": ["laptop"],
  "edit-who": ["laptop"],
  "edit-date": ["laptop"],
  "edit-date-why": ["laptop", "wide"],
  "panel-edit-title": ["laptop"],
  "panel-edit-notes": ["laptop"],
  "panel-details": ["laptop"],
  "page-edit": ["laptop", "wide"],
  "people-edit": ["laptop"],
  "tasks-add": ["laptop"],
  "projects-add-steps": ["laptop"],
  "panel-add": ["laptop"],
  "add-dialog": ["laptop"],
  "record-page-project": ["laptop", "wide"],
  "record-page-project-step-open": ["laptop"],
  "record-page-decision": ["laptop"],
  "phone-tasks": ["phone"],
  "phone-tasks-empty": ["phone"],
  "phone-projects": ["phone"],
  "phone-move": ["phone"],
  "phone-needs-you": ["phone"],
  "phone-captures": ["phone"],
  "phone-shell-more": ["phone"],
  "phone-record": ["phone"],
  "phone-record-details-open": ["phone"],
  "phone-edit-date": ["phone"],
  "phone-edit-title": ["phone"],
  "phone-record-decision": ["phone"],
  "phone-record-project": ["phone"],
  "phone-record-party": ["phone"],
  "phone-add": ["phone"],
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
  "tasks-panel-long-notes": ["laptop"],
  "tasks-panel-long-notes-open": ["laptop"],
  "tasks-panel-party": [],
  "tasks-panel-place": [],
  "tasks-panel-phase": [],
  "tasks-panel-back": ["laptop"],
  "tasks-panel-history-open": [],
  "tasks-panel-loading": ["laptop"],
  "tasks-panel-error": [],
  "tasks-panel-not-found": ["laptop"],
  "record-page-project-empty": [],
  "record-page-long-notes": ["laptop", "wide", "phone"],
  "record-page-long-notes-open": ["laptop", "wide", "phone"],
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

const PRIMITIVE = /^primitive-/;

const pascal = (name: string) =>
  name.replace(/(^|-)(\w)/g, (_, __, c: string) => c.toUpperCase());

/** The scenarios of `names`, each loading the component `pick` takes from its module. */
function scenarios<M>(
  load: () => Promise<M>,
  names: Record<string, BaselineProject[]>,
  pick: (module: M, name: string) => ComponentType,
  shell?: true,
): Record<string, Scenario> {
  return Object.fromEntries(
    Object.entries(names).map(([name, baselines]) => [
      name,
      { load: () => load().then((m) => pick(m, name)), baselines, shell },
    ]),
  );
}

/** The export named for the scenario in PascalCase. */
const named = <M>(module: M, name: string) =>
  module[pascal(name) as keyof M] as ComponentType;

export const SCENARIOS: Record<string, Scenario> = {
  ...scenarios(
    () => import("./primitives"),
    PRIMITIVE_SCENARIOS,
    (m, name) => named(m, `${name.replace(PRIMITIVE, "")}-scenario`),
  ),
  ...scenarios(
    () => import("./home-table"),
    TABLE_SCENARIOS,
    (m) => m.TableScenario,
  ),
  ...scenarios(() => import("./record-scenarios"), RECORD_SCENARIOS, named),
  ...scenarios(() => import("./home-shell"), SHELL_SCENARIOS, named, true),
  ...scenarios(
    () => import("./primitives"),
    Object.fromEntries(
      STATE_MARKS.map((mark) => [`primitive-${mark}`, ["laptop"]]),
    ),
    (m, name) => m.STATE_SCENARIOS[name.replace(PRIMITIVE, "") as StateMark],
  ),
};
