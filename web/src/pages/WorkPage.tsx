import { Inbox, ListChecks, Network, Plus } from "lucide-react";
import { useId, useState } from "react";
import { Link } from "react-router";
import type {
  FinishedProject,
  FirstViewProject,
  FirstViewResponse,
} from "@/api/generated/model";
import { useGetFirstView } from "@/api/generated/work/work";
import { Button } from "@/components/Button";
import { Dialog } from "@/components/Dialog";
import { DisclosureButton } from "@/components/ExpandChevron";
import { Loaded, Page } from "@/components/Page";
import { SectionEmpty, SectionList } from "@/components/Section";
import { ToneBadge } from "@/components/ToneBadge";
import { type Answered, AnsweredNotice } from "@/components/work/Answer";
import { CaptureList } from "@/components/work/CaptureList";
import type { Doable } from "@/components/work/DoneButton";
import { FirstViewSection } from "@/components/work/FirstViewSection";
import { ItemForm } from "@/components/work/ItemForm";
import { ItemTitle } from "@/components/work/ItemTitle";
import { ProjectProgress } from "@/components/work/ProjectProgress";
import { UndoDone } from "@/components/work/UndoNotice";
import { WorkLine } from "@/components/work/WorkLine";
import { useWorkData } from "@/hooks/useWorkData";
import { actionLinkClass } from "@/lib/input-styles";
import { itemPath } from "@/lib/work";

/**
 * The first view, in the server's order: what needs the reader, what they decide, then
 * each project; waits and firm dues after, and one line for whatever is empty.
 */
export function WorkPage() {
  const query = useGetFirstView();
  const { index } = useWorkData();
  const [adding, setAdding] = useState(false);
  const [done, setDone] = useState<Doable | null>(null);
  const [answered, setAnswered] = useState<Answered | null>(null);
  const close = () => setAdding(false);

  return (
    <Page width="4xl" icon={<ListChecks className="size-6" />} title="Work">
      <Loaded query={query} label="Loading the work...">
        {(view) => (
          <div className="space-y-4 sm:space-y-6">
            {view.imported && (
              <p className="text-sm text-muted-foreground">{view.imported}</p>
            )}
            <ReviewNotice view={view} />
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
            <FirstViewSection
              id="work-needs-you"
              title="Needs you"
              items={view.needs_you}
            >
              {(line) => (
                <WorkLine
                  key={line.id}
                  line={line}
                  onDone={setDone}
                  onAnswered={setAnswered}
                />
              )}
            </FirstViewSection>
            <CaptureList view={view} index={index} />
            <ToDecide view={view} />
            <Projects view={view} onAdd={() => setAdding(true)} />
            <FirstViewSection
              id="work-waiting"
              title="Waiting on others"
              items={view.waiting}
            >
              {(line) => (
                <WorkLine key={line.id} line={line} onDone={setDone} />
              )}
            </FirstViewSection>
            <FirstViewSection
              id="work-firm"
              title="Firm dues"
              items={view.firm_dues}
            >
              {(line) => (
                <WorkLine key={line.id} line={line} onDone={setDone} />
              )}
            </FirstViewSection>
            {view.none_recorded && (
              <p className="text-sm text-muted-foreground">
                {view.none_recorded}
              </p>
            )}
            <nav aria-label="More work" className="flex flex-wrap gap-2">
              <Link to="/work/places" className={actionLinkClass}>
                <Network className="size-4" />
                Views
              </Link>
              <Link to="/work/review" className={actionLinkClass}>
                <Inbox className="size-4" />
                Agent changes
              </Link>
              <Link to="/work/records" className={actionLinkClass}>
                Parties and places
              </Link>
            </nav>
          </div>
        )}
      </Loaded>

      <Dialog open={adding} onClose={close} title="Add a project">
        {adding && <ItemForm item={null} type="project" onDone={close} />}
      </Dialog>
    </Page>
  );
}

/** Agent changes on the reader's items, linked to the review page. */
function ReviewNotice({ view }: { view: FirstViewResponse }) {
  if (!view.agent_line) return null;
  return (
    <Link
      to="/work/review"
      className="flex items-center justify-between gap-3 rounded-lg border border-warning-border bg-warning-muted px-4 py-3 text-sm text-warning-muted-foreground"
    >
      <span className="flex items-center gap-2">
        <Inbox className="size-4 shrink-0" aria-hidden />
        {view.agent_line}
      </span>
      <span className="font-medium underline">Review</span>
    </Link>
  );
}

/** Decisions the reader makes now; the shared ones behind one line; blocked ones counted. */
function ToDecide({ view }: { view: FirstViewResponse }) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const ours = view.ours_to_decide;
  const footer = (ours.length > 0 || view.blocked_decisions) && (
    <div className="mt-2 space-y-1">
      {ours.length > 0 && (
        <>
          <DisclosureButton
            expanded={open}
            onToggle={() => setOpen(!open)}
            controls={listId}
          >
            Ours to decide ({ours.length})
          </DisclosureButton>
          {open && (
            <SectionList id={listId}>
              {ours.map((line) => (
                <WorkLine key={line.id} line={line} />
              ))}
            </SectionList>
          )}
        </>
      )}
      {view.blocked_decisions && (
        <p className="text-sm text-muted-foreground">
          {view.blocked_decisions}
        </p>
      )}
    </div>
  );
  return (
    <FirstViewSection
      id="work-decide"
      title="To decide"
      items={view.to_decide}
      footer={footer || undefined}
    >
      {(line) => <WorkLine key={line.id} line={line} />}
    </FirstViewSection>
  );
}

/**
 * Each open project with its status, forecast, and tasks done, in the server's order;
 * then one line that opens the Done projects.
 */
function Projects({
  view,
  onAdd,
}: {
  view: FirstViewResponse;
  onAdd: () => void;
}) {
  const empty = view.projects.length === 0;
  return (
    <FirstViewSection
      id="work-projects"
      title="Projects"
      items={view.projects}
      action={
        <Button
          variant="secondary"
          size="sm"
          icon={<Plus className="size-4" />}
          onClick={onAdd}
        >
          Add a project
        </Button>
      }
      footer={
        (empty || view.finished.length > 0) && (
          <>
            {empty && <SectionEmpty>No open projects.</SectionEmpty>}
            <Finished projects={view.finished} />
          </>
        )
      }
    >
      {(project) => <ProjectRow key={project.id} project={project} />}
    </FirstViewSection>
  );
}

/** One line, "Finished and agreed (n)", that opens the Done projects; none when n is 0. */
function Finished({ projects }: { projects: FinishedProject[] }) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  if (projects.length === 0) return null;
  return (
    <div className="mt-2">
      <DisclosureButton
        expanded={open}
        onToggle={() => setOpen(!open)}
        controls={listId}
      >
        Finished and agreed ({projects.length})
      </DisclosureButton>
      {open && (
        <SectionList id={listId}>
          {projects.map((project) => (
            <li key={project.id} className="space-y-0.5 py-2.5">
              <ItemTitle
                path={itemPath({ ...project, type: "project" })}
                className="font-medium"
              >
                {project.title}
              </ItemTitle>
              {project.meta && (
                <p className="text-sm text-muted-foreground">{project.meta}</p>
              )}
            </li>
          ))}
        </SectionList>
      )}
    </div>
  );
}

function ProjectRow({ project }: { project: FirstViewProject }) {
  return (
    <li className="space-y-1 py-2.5">
      <div className="flex items-start justify-between gap-3">
        <ItemTitle
          path={itemPath({ ...project, type: "project" })}
          className="font-medium"
        >
          {project.title}
        </ItemTitle>
        {project.late && <ToneBadge tone="destructive">Late</ToneBadge>}
      </div>
      <ProjectProgress project={project} />
    </li>
  );
}
