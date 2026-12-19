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
}

const primitives = () => import("./primitives");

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
