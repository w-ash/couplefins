/**
 * The record panel, the record pages and the toast, drawn from the record builders on
 * the dev fixture route. Each scenario that needs a click or a key does it once on
 * mount, after the first frame.
 */
import { useEffect, useState } from "react";
import { ApiError } from "@/api/client";
import type { RecordResponse } from "@/api/generated/model";
import { RecordPage } from "@/components/home/record/RecordPage";
import { linkOf, type RecordLink } from "@/components/home/record/record";
import { useUndoableWrite } from "@/hooks/useUndoableWrite";
import { W } from "@/lib/home-words";
import {
  answers,
  decisionRecord,
  field,
  IDS,
  LONG_TITLE,
  partyRecord,
  phaseRecord,
  placeRecord,
  projectRecord,
  statusAction,
  taskRecord,
} from "@/test/home/record-builders";
import {
  type Answer,
  Fixture,
  Pane,
  PanelHost,
  Placeholder,
} from "./record-fixtures";

const frames = (n: number) =>
  new Promise<void>((done) => {
    const next = (left: number) =>
      left === 0 ? done() : requestAnimationFrame(() => next(left - 1));
    next(n);
  });

/**
 * Runs `act` once, after the scenario's first frame. Until it and the frames after it
 * are done the scenario shows a pending mark, which the fixture spec waits out; if it
 * throws, the scenario shows an error mark, which fails the spec.
 */
function useOnMount(act: () => unknown) {
  const [pending, setPending] = useState(true);
  const [failed, setFailed] = useState<string | null>(null);
  // biome-ignore lint/correctness/useExhaustiveDependencies: once, on mount.
  useEffect(() => {
    // StrictMode mounts twice; only the run that is not cleaned up acts.
    let cancelled = false;
    void (async () => {
      await frames(2);
      if (cancelled) return;
      try {
        await act();
        await frames(3);
      } catch (error) {
        setFailed(String(error));
      } finally {
        setPending(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);
  if (failed) return <p data-scenario-error>{failed}</p>;
  return pending && <span data-scenario-pending hidden />;
}

/** Clicks the element `selector` names; a selector that finds none fails the scenario. */
const click = (selector: string) => () => {
  const target = document.querySelector<HTMLElement>(selector);
  if (!target) throw new Error(`No element for ${selector}`);
  target.click();
};

/** Every record the house has, so a link in the panel opens one. */
const HOUSE: RecordResponse[] = [
  taskRecord(),
  decisionRecord(),
  projectRecord(),
  partyRecord(),
  placeRecord(),
  phaseRecord(),
];

/** The house, with `record` in place of the one it replaces. */
function house(record?: RecordResponse): [RecordLink, Answer][] {
  return HOUSE.map((r) => {
    const shown = record && r.id === record.id ? record : r;
    return [linkOf(shown), shown];
  });
}

/** The Tasks page with `record` open in the panel; `act` runs once it shows. */
function PanelScenario({
  record,
  act,
}: {
  record: RecordResponse;
  act?: () => void;
}) {
  const pending = useOnMount(() => act?.());
  return (
    <Fixture records={house(record)} panel>
      <Pane title="Tasks" />
      <PanelHost start={linkOf(record)} />
      {pending}
    </Fixture>
  );
}

const TASK_LINK: RecordLink = { kind: "task", id: IDS.task };

/** The panel for a record the read answers with `answer`. */
function PanelStateScenario({ answer }: { answer: Answer }) {
  return (
    <Fixture records={[[TASK_LINK, answer]]} panel>
      <Pane title="Tasks" />
      <PanelHost start={TASK_LINK} />
    </Fixture>
  );
}

/** A record's page, with a stand-in for its work table, and a record open beside it. */
function PageScenario({
  record,
  work,
  open,
}: {
  record: RecordResponse;
  work?: string;
  open?: RecordResponse;
}) {
  return (
    <Fixture records={house(record)} panel={Boolean(open)}>
      <RecordPage
        link={linkOf(record)}
        work={work ? <Placeholder label={work} /> : undefined}
      />
      {open && <PanelHost start={linkOf(open)} />}
    </Fixture>
  );
}

const PROJECT_LINK: RecordLink = { kind: "project", id: IDS.project };

function PageStateScenario({ answer }: { answer: Answer }) {
  return (
    <Fixture records={[[PROJECT_LINK, answer]]}>
      <RecordPage link={PROJECT_LINK} />
    </Fixture>
  );
}

/** A write the toast reports: done, then what its Undo answers. */
type ToastCase = {
  title?: string;
  refused?: boolean;
  undo?: "undone" | "changed" | "error";
};

function ToastWrite({
  title = "Pour the garden path",
  refused,
  undo,
}: ToastCase) {
  const write = useUndoableWrite<string>({
    write: async () => {
      if (refused) {
        throw new ApiError(422, "REFUSED", "Its steps are not done yet");
      }
      return {
        undo: async () => {
          if (undo === "error") throw new ApiError(500, "SERVER", "Down");
          return { undone: undo !== "changed" };
        },
      };
    },
    words: W["toast.done"],
    subject: (t) => t,
  });
  return useOnMount(async () => {
    await write.run(title);
    if (!undo) return;
    await frames(2);
    window.dispatchEvent(
      new KeyboardEvent("keydown", { key: "z", ctrlKey: true }),
    );
  });
}

function ToastScenario({
  panel,
  ...cases
}: ToastCase & { panel?: RecordResponse }) {
  return (
    <Fixture records={house()} panel={Boolean(panel)}>
      <Pane title="Tasks" />
      {panel && <PanelHost start={linkOf(panel)} />}
      <ToastWrite {...cases} />
    </Fixture>
  );
}

const empty = { editable: true } as const;

const NO_CHASE = taskRecord().actions.filter((a) => a.key !== "chased");

const cellOf = (record: RecordResponse, key: string) =>
  record.fields.find((f) => f.key === key)?.cell ?? {};
const projectField = cellOf(taskRecord(), "project");
const phaseField = cellOf(projectRecord(), "phase");

export const TasksPanelTask = () => <PanelScenario record={taskRecord()} />;
export const TasksPanelTaskDone = () => (
  <PanelScenario
    record={taskRecord({
      done: true,
      toggle: statusAction("reopen", "Reopen", IDS.task, "open", "done"),
      status: { text: "Done", tone: "muted" },
      flags: [],
      actions: NO_CHASE,
      // Done, it is no longer late.
      fields: taskRecord().fields.map((f) => ({
        ...f,
        cell: { ...f.cell, tone: null },
      })),
    })}
  />
);
export const TasksPanelTaskMissing = () => (
  <PanelScenario
    record={taskRecord({
      flags: [],
      status: { text: "Ready", tone: "primary" },
      notes: null,
      actions: NO_CHASE,
      // A task sends an empty field only where it can be set.
      fields: [
        field("who", "Who", {
          text: "Nobody yet",
          tone: "muted",
          editable: true,
        }),
        field("due", "Due", empty),
        field("project", "Project", projectField),
      ],
      lists: [],
      history_count: 0,
    })}
  />
);
export const TasksPanelLongTitle = () => (
  <PanelScenario record={taskRecord({ title: LONG_TITLE })} />
);
export const TasksPanelMoreOpen = () => (
  <PanelScenario
    record={taskRecord()}
    act={click('aside [aria-haspopup="menu"]')}
  />
);
export const TasksPanelDecisionOpen = () => (
  <PanelScenario record={decisionRecord()} />
);
export const TasksPanelDecisionPicked = () => (
  <PanelScenario
    record={decisionRecord()}
    act={click('aside input[type="radio"]')}
  />
);
export const TasksPanelDecisionDecided = () => (
  <PanelScenario
    record={decisionRecord({
      done: true,
      status: { text: "Decided", tone: "primary" },
      actions: [
        { key: "change", label: "Change" },
        { key: "reopen_choice", label: "Reopen" },
      ],
      // The chosen option shows the answer. Decided, it has no date to decide by,
      // and with no pick open, the pick is a field.
      fields: [
        field("decided", "Decided", { text: "Alice · Dec 3" }),
        ...decisionRecord().fields.flatMap((f) =>
          f.key === "decide_by"
            ? []
            : f.key === "changed"
              ? [field("pick", "Pick", { text: "One" }), f]
              : [f],
        ),
      ],
      form: {
        ...decisionRecord().form,
        status: "decided",
      } as RecordResponse["form"],
      // No pick is open on a decided decision.
      pick: null,
      options: decisionRecord().options.map((o) => ({
        ...o,
        actions: [],
        status:
          o.id === IDS.optionA
            ? { text: "Chosen", tone: "primary" }
            : { text: "Not chosen", tone: "muted" },
      })),
    })}
  />
);
export const TasksPanelProposed = () => (
  <PanelScenario
    record={taskRecord({
      title: "Seal the attic hatch",
      status: { text: "Proposed", tone: "muted" },
      flags: [],
      // A proposal is answered, not marked done.
      can_complete: false,
      toggle: null,
      actions: [...answers(IDS.task), { key: "change", label: "Change" }],
      form: {
        ...taskRecord().form,
        status: "proposed",
      } as RecordResponse["form"],
    })}
  />
);
export const TasksPanelProject = () => (
  <PanelScenario record={projectRecord()} />
);
export const TasksPanelParty = () => <PanelScenario record={partyRecord()} />;
export const TasksPanelPlace = () => <PanelScenario record={placeRecord()} />;
export const TasksPanelPhase = () => <PanelScenario record={phaseRecord()} />;
export const TasksPanelBack = () => (
  <PanelScenario
    record={taskRecord()}
    act={click('aside dd a[href^="/home/people/"]')}
  />
);
export const TasksPanelHistoryOpen = () => (
  <PanelScenario
    record={taskRecord()}
    act={click("aside button[aria-expanded]:not([aria-haspopup])")}
  />
);
export const TasksPanelLoading = () => <PanelStateScenario answer="pending" />;
export const TasksPanelError = () => <PanelStateScenario answer={500} />;
export const TasksPanelNotFound = () => <PanelStateScenario answer={404} />;

const STEPS = "Steps (HomeTable): open steps in Order, Done folded";

export const RecordPageProject = () => (
  <PageScenario record={projectRecord()} work={STEPS} />
);
export const RecordPageProjectByStatus = () => (
  <PageScenario
    record={projectRecord()}
    work="Steps (HomeTable): grouped by Status"
  />
);
export const RecordPageProjectStepOpen = () => (
  <PageScenario record={projectRecord()} work={STEPS} open={taskRecord()} />
);
export const RecordPageProjectEmpty = () => (
  <PageScenario
    record={projectRecord({
      title: "Fence",
      status: { text: "Not started", tone: "muted" },
      flags: [],
      notes: null,
      fields: [
        field("owner", "Who", empty),
        field("phase", "Phase", phaseField),
        field("priority", "Priority", { text: "Could", editable: true }),
        field("target", "Due", empty),
      ],
      lists: [],
      history_count: 1,
    })}
    work="Steps (HomeTable): empty"
  />
);
export const RecordPageDecision = () => (
  <PageScenario record={decisionRecord()} />
);
export const RecordPageTask = () => <PageScenario record={taskRecord()} />;
export const RecordPageParty = () => (
  <PageScenario
    record={partyRecord()}
    work="Their work (HomeTable), grouped by project"
  />
);
export const RecordPagePlace = () => (
  <PageScenario
    record={placeRecord()}
    work="Work here (HomeTable), grouped by project"
  />
);
export const RecordPagePlaceByStatus = () => (
  <PageScenario
    record={placeRecord()}
    work="Work here (HomeTable), grouped by Status"
  />
);
export const RecordPagePhase = () => (
  <PageScenario
    record={phaseRecord()}
    work="Projects (HomeTable), grouped by priority"
  />
);
export const RecordPageLoading = () => <PageStateScenario answer="pending" />;
export const RecordPageNotFound = () => <PageStateScenario answer={404} />;

export const ToastDone = () => <ToastScenario />;
export const ToastUndone = () => <ToastScenario undo="undone" />;
export const ToastChangedSince = () => <ToastScenario undo="changed" />;
export const ToastUndoError = () => <ToastScenario undo="error" />;
export const ToastRefused = () => <ToastScenario refused />;
export const ToastLongTitle = () => <ToastScenario title={LONG_TITLE} />;
export const ToastOverPanel = () => <ToastScenario panel={taskRecord()} />;
