import { FolderKanban, Plus } from "lucide-react";
import { useEffect, useId, useState } from "react";
import { useParams } from "react-router";
import type {
  FirstViewLine,
  ItemType,
  WorkItemResponse,
} from "@/api/generated/model";
import { useGetProjectPage } from "@/api/generated/work/work";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { Dialog } from "@/components/Dialog";
import { DisclosureButton, ExpandChevron } from "@/components/ExpandChevron";
import { Loaded, Page } from "@/components/Page";
import { Section, SectionEmpty, SectionList } from "@/components/Section";
import { ToneBadge } from "@/components/ToneBadge";
import {
  AnswerButtons,
  type Answered,
  AnsweredNotice,
} from "@/components/work/Answer";
import { DateForm } from "@/components/work/DateForm";
import type { Doable } from "@/components/work/DoneButton";
import { FirstViewSection, useFold } from "@/components/work/FirstViewSection";
import { HeldNotes } from "@/components/work/HeldNotes";
import { HistoryList } from "@/components/work/HistoryList";
import { ItemForm } from "@/components/work/ItemForm";
import { LinksForm } from "@/components/work/LinksForm";
import { CostLines } from "@/components/work/PlanFigures";
import { ProjectProgress } from "@/components/work/ProjectProgress";
import { RowAction } from "@/components/work/RowAction";
import { UndoDone } from "@/components/work/UndoNotice";
import { WorkLine } from "@/components/work/WorkLine";
import { useRowFromHash } from "@/hooks/useRowFromHash";
import { useWorkData } from "@/hooks/useWorkData";
import {
  itemFacts,
  itemRowId,
  type TrackerIndex,
  TYPE_LABELS,
  WORK_BACK,
} from "@/lib/work";

type Editing =
  | { kind: "change"; item: WorkItemResponse }
  | { kind: "dates"; item: WorkItemResponse }
  | { kind: "links"; item: WorkItemResponse }
  | { kind: "add"; type: ItemType; parentId: string }
  | null;

function editTitle(editing: Editing): string {
  switch (editing?.kind) {
    case "add":
      return `Add a ${TYPE_LABELS[editing.type].toLowerCase()}`;
    case "change":
      return `Change ${editing.item.title}`;
    case "dates":
      return "Set a date";
    case "links":
      return "Blockers and places";
    case undefined:
      return "";
  }
}

/** What a row needs from the page: the tracker, the open row, and the page's actions. */
interface RowContext {
  index: TrackerIndex;
  open: string | null;
  lit: string | null;
  onToggle: (rowId: string) => void;
  onEdit: (editing: Editing) => void;
  onDone: (item: Doable) => void;
  onAnswered: (answered: Answered) => void;
}

/**
 * A project: its line as the first view shows it (status, forecast with its reason,
 * and a bar), its owner and target, then its work as the server groups it: Next,
 * Waiting, and what is settled, folded. A task opens in place to its facts, its row
 * actions, and its history; a decision opens on its own page.
 */
export function WorkProjectPage() {
  const { id = "" } = useParams();
  const { tracker, index, isLoading, error, refetch } = useWorkData();
  const project = index.items.get(id);
  const view = useGetProjectPage(id, {
    query: { enabled: project?.type === "project" },
  });
  const [editing, setEditing] = useState<Editing>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [done, setDone] = useState<Doable | null>(null);
  const [answered, setAnswered] = useState<Answered | null>(null);
  const close = () => setEditing(null);
  const lit = useRowFromHash(Boolean(view.data));
  useEffect(() => {
    if (lit) setOpen(lit);
  }, [lit]);
  const isLit = (line: FirstViewLine) => itemRowId(line.id) === lit;
  const rows: RowContext = {
    index,
    open,
    lit,
    onToggle: (rowId) => setOpen(open === rowId ? null : rowId),
    onEdit: setEditing,
    onDone: setDone,
    onAnswered: setAnswered,
  };

  return (
    <Page
      width="4xl"
      icon={<FolderKanban className="size-6" />}
      title={project?.title}
      back={WORK_BACK}
    >
      <Loaded
        query={{
          data: project && view.data ? { project, page: view.data } : undefined,
          isLoading: isLoading || view.isLoading,
          error: error ?? view.error,
          refetch: () => {
            void refetch();
            void view.refetch();
          },
        }}
        label="Loading the project..."
        notFound={{
          icon: <FolderKanban />,
          heading: "No such project",
          description:
            "It may have been merged into another. Go back to Work to find it.",
        }}
      >
        {({ project, page }) => (
          <div className="space-y-4 sm:space-y-6">
            {done && (
              <UndoDone
                key={done.id}
                item={done}
                onClose={() => setDone(null)}
              />
            )}
            {answered && (
              <AnsweredNotice
                answered={answered}
                onClose={() => setAnswered(null)}
              />
            )}
            <Card className="space-y-3">
              <div className="space-y-1">
                {page.project.late && (
                  <ToneBadge tone="destructive">Late</ToneBadge>
                )}
                <ProjectProgress project={page.project} />
              </div>
              {page.facts && (
                <p className="text-sm text-muted-foreground">{page.facts}</p>
              )}
              {project.notes && (
                <p className="whitespace-pre-line text-sm text-foreground">
                  {project.notes}
                </p>
              )}
              <HeldNotes held={project.held} names={index.names} />
              {project.status === "proposed" && (
                <AnswerButtons item={project} onAnswered={setAnswered} />
              )}
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  variant="secondary"
                  icon={<Plus className="size-4" />}
                  onClick={() =>
                    setEditing({
                      kind: "add",
                      type: "task",
                      parentId: project.id,
                    })
                  }
                >
                  Add a task
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  icon={<Plus className="size-4" />}
                  onClick={() =>
                    setEditing({
                      kind: "add",
                      type: "decision",
                      parentId: project.id,
                    })
                  }
                >
                  Add a decision
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => setEditing({ kind: "change", item: project })}
                >
                  Change the project
                </Button>
              </div>
            </Card>

            {page.next.length + page.waiting.length + page.settled.length ===
              0 && (
              <Card>
                <SectionEmpty>
                  Nothing under it yet. Add a task or a decision.
                </SectionEmpty>
              </Card>
            )}
            <FirstViewSection
              id="work-next"
              title="Next"
              items={page.next}
              reveal={isLit}
            >
              {(line) => <Row key={line.id} line={line} rows={rows} />}
            </FirstViewSection>
            <FirstViewSection
              id="work-waiting"
              title="Waiting"
              items={page.waiting}
              reveal={isLit}
            >
              {(line) => <Row key={line.id} line={line} rows={rows} />}
            </FirstViewSection>
            <Settled
              heading={page.settled_heading}
              lines={page.settled}
              rows={rows}
              reveal={page.settled.some(isLit)}
            />

            <CostLines
              itemId={project.id}
              empty="The plan model has no cost lines for this project."
            />

            <HistoryList recordId={project.id} names={index.names} />
          </div>
        )}
      </Loaded>

      <Dialog
        open={editing !== null}
        onClose={close}
        title={editTitle(editing)}
      >
        {(editing?.kind === "change" || editing?.kind === "add") && (
          <ItemForm
            item={editing.kind === "change" ? editing.item : null}
            type={editing.kind === "add" ? editing.type : undefined}
            parentId={editing.kind === "add" ? editing.parentId : null}
            onDone={close}
          />
        )}
        {editing?.kind === "dates" && (
          <DateForm item={editing.item} onDone={close} />
        )}
        {editing?.kind === "links" && tracker && (
          <LinksForm
            item={index.items.get(editing.item.id) ?? editing.item}
            tracker={tracker}
            names={index.names}
            onDone={close}
          />
        )}
      </Dialog>
    </Page>
  );
}

/** Settled work, folded behind one line with its count; it opens for a linked row. */
function Settled({
  heading,
  lines,
  rows,
  reveal,
}: {
  heading: string;
  lines: FirstViewLine[];
  rows: RowContext;
  reveal: boolean;
}) {
  const [shown, setShown] = useFold(reveal);
  const listId = useId();
  if (lines.length === 0) return null;
  return (
    <Section id="work-settled" title={heading}>
      <DisclosureButton
        expanded={shown}
        onToggle={() => setShown(!shown)}
        controls={listId}
      >
        {shown ? "Hide them" : `Show ${lines.length}`}
      </DisclosureButton>
      {shown && (
        <SectionList id={listId}>
          {lines.map((line) => (
            <Row key={line.id} line={line} rows={rows} />
          ))}
        </SectionList>
      )}
    </Section>
  );
}

/**
 * One item of the project: its line, the changes held on it, and for a task a title
 * that opens its facts, its row actions, and its history in place.
 */
function Row({ line, rows }: { line: FirstViewLine; rows: RowContext }) {
  const item = rows.index.items.get(line.id);
  const rowId = itemRowId(line.id);
  const isOpen = rows.open === rowId;
  const task = line.type === "task";
  const detailsId = useId();
  return (
    <WorkLine
      line={line}
      id={rowId}
      lit={rows.lit === rowId}
      onDone={rows.onDone}
      onAnswered={rows.onAnswered}
      title={
        task ? (
          <button
            type="button"
            aria-expanded={isOpen}
            aria-controls={detailsId}
            onClick={() => rows.onToggle(rowId)}
            className="flex min-h-6 items-start gap-1 rounded-sm text-left font-medium text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            {line.title}
            <span className="mt-1">
              <ExpandChevron expanded={isOpen} />
            </span>
          </button>
        ) : undefined
      }
    >
      {item && <HeldNotes held={item.held} names={rows.index.names} />}
      {task && isOpen && item && (
        <div
          id={detailsId}
          className="space-y-3 border-l-2 border-border-muted pl-3"
        >
          <TaskDetails item={item} rows={rows} />
        </div>
      )}
    </WorkLine>
  );
}

/** A task's facts with their sources, its row actions, and its history. */
function TaskDetails({
  item,
  rows,
}: {
  item: WorkItemResponse;
  rows: RowContext;
}) {
  const facts = itemFacts(item, rows.index);
  return (
    <>
      {facts && <p className="text-sm text-muted-foreground">{facts}</p>}
      {item.notes && (
        <p className="whitespace-pre-line text-sm text-foreground">
          {item.notes}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-1">
        <RowAction
          label="Change"
          item={item.title}
          onClick={() => rows.onEdit({ kind: "change", item })}
        />
        <RowAction
          label="Dates"
          item={item.title}
          onClick={() => rows.onEdit({ kind: "dates", item })}
        />
        <RowAction
          label="Blockers and places"
          item={item.title}
          onClick={() => rows.onEdit({ kind: "links", item })}
        />
      </div>
      <HistoryList recordId={item.id} names={rows.index.names} bare />
    </>
  );
}
