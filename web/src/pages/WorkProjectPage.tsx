import { FolderKanban, Plus } from "lucide-react";
import { type ReactNode, useEffect, useId, useState } from "react";
import { useParams } from "react-router";
import type {
  ItemType,
  ProjectRowResponse,
  WorkItemResponse,
} from "@/api/generated/model";
import { useGetProjectPage } from "@/api/generated/work/work";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { Dialog } from "@/components/Dialog";
import { DisclosureButton } from "@/components/ExpandChevron";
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
import { HistorySection } from "@/components/work/HistoryList";
import { ItemForm } from "@/components/work/ItemForm";
import { LinksForm } from "@/components/work/LinksForm";
import { MoreActions } from "@/components/work/MoreActions";
import { CostLines } from "@/components/work/PlanFigures";
import { ProjectProgress } from "@/components/work/ProjectProgress";
import { ProjectRow, type RowEdit } from "@/components/work/ProjectRow";
import { UndoDone } from "@/components/work/UndoNotice";
import { useRowFromHash } from "@/hooks/useRowFromHash";
import { useWorkData } from "@/hooks/useWorkData";
import { itemRowId, TYPE_LABELS, WORK_BACK } from "@/lib/work";

type Editing =
  | { kind: RowEdit; item: WorkItemResponse }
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

/**
 * A project: its line as the first view shows it (status, forecast with its reason,
 * and a bar), its owner and target, then its work as the server groups it: Next,
 * Waiting, and what is settled, folded (`ProjectRow`). Its costs, when it has any, and
 * its history close the page.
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
  const isLit = (row: ProjectRowResponse) => itemRowId(row.line.id) === lit;
  const projectRow = (row: ProjectRowResponse, settled: boolean) => {
    const rowId = itemRowId(row.line.id);
    return (
      <ProjectRow
        key={row.line.id}
        row={row}
        item={index.items.get(row.line.id)}
        settled={settled}
        open={open === rowId}
        lit={isLit(row)}
        onToggle={() => setOpen(open === rowId ? null : rowId)}
        onEdit={(kind, item) => setEditing({ kind, item })}
        onDone={setDone}
        onAnswered={setAnswered}
      />
    );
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
                <MoreActions
                  label={`More for ${project.title}`}
                  actions={[
                    {
                      label: "Add a decision",
                      onSelect: () =>
                        setEditing({
                          kind: "add",
                          type: "decision",
                          parentId: project.id,
                        }),
                    },
                    {
                      label: "Change the project",
                      onSelect: () =>
                        setEditing({ kind: "change", item: project }),
                    },
                  ]}
                />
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
              {(row) => projectRow(row, false)}
            </FirstViewSection>
            <FirstViewSection
              id="work-waiting"
              title="Waiting"
              items={page.waiting}
              reveal={isLit}
            >
              {(row) => projectRow(row, false)}
            </FirstViewSection>
            <Settled
              heading={page.settled_heading}
              rows={page.settled}
              reveal={page.settled.some(isLit)}
            >
              {(row) => projectRow(row, true)}
            </Settled>

            <CostLines itemId={project.id} />

            <HistorySection recordId={project.id} />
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
  rows,
  reveal,
  children,
}: {
  heading: string;
  rows: ProjectRowResponse[];
  reveal: boolean;
  children: (row: ProjectRowResponse) => ReactNode;
}) {
  const [shown, setShown] = useFold(reveal);
  const listId = useId();
  if (rows.length === 0) return null;
  return (
    <Section id="work-settled" title={heading}>
      <DisclosureButton
        expanded={shown}
        onToggle={() => setShown(!shown)}
        controls={listId}
      >
        {shown ? "Hide" : `Show ${rows.length}`}
      </DisclosureButton>
      {shown && <SectionList id={listId}>{rows.map(children)}</SectionList>}
    </Section>
  );
}
