import { Fragment, type ReactNode, useEffect, useId, useRef } from "react";
import type { ActionKey, LinkKind, ListKind } from "@/api/generated/model";
import { CostLines } from "@/components/home/PlanFigures";
import { PageError, PageLoading } from "@/components/PageStates";
import { type ListScope, useHomeList } from "@/hooks/useHomeList";
import { useKeepFocusIn } from "@/hooks/useKeepFocus";
import { W } from "@/lib/home-words";
import { HOME_ROOT } from "@/lib/navigation";
import { HomeBody } from "@/pages/home/HomeBody";
import { HomeHeader } from "@/pages/home/HomeHeader";
import { HomeList } from "@/pages/home/HomeList";
import { pageRoute } from "@/pages/home/ListPage";
import { RecordActions } from "./RecordActions";
import { RecordBody, RecordHistory, RecordMark, usePicked } from "./RecordBody";
import { RecordLinkText } from "./RecordLinkText";
import { isNotFound, RecordNotFound, shownRecord } from "./RecordMissing";
import { LIST_PAGES, listWordKey, type RecordLink, useRecord } from "./record";

/**
 * Each kind's work on its page: the list read beside the record and the scope that
 * narrows it to the record, which of the record's lists the page still shows (the work
 * shows the rest), and the record's action the work's Add rows stand for. A task and a
 * decision have none.
 */
const WORK: Partial<
  Record<
    LinkKind,
    {
      list: ListKind;
      scope: keyof ListScope;
      shows: (list: string) => boolean;
      adds?: ActionKey;
    }
  >
> = {
  project: {
    list: "tasks",
    scope: "project",
    shows: (l) => l !== "steps",
    adds: "add_step",
  },
  party: { list: "tasks", scope: "party", shows: (l) => l === "members" },
  place: { list: "tasks", scope: "place", shows: (l) => l === "inside" },
  phase: { list: "projects", scope: "phase", shows: (l) => l !== "projects" },
};

/** A record's work as its page lists it, with the record above it in the one scroller. */
function RecordWork({
  link,
  work,
  labelledBy,
  before,
  after,
}: {
  link: RecordLink;
  work: NonNullable<(typeof WORK)[LinkKind]>;
  /** The id of the page's heading, which names the table. */
  labelledBy: string;
  before: ReactNode;
  after: ReactNode;
}) {
  const { label, icon: Icon } = pageRoute(
    `${HOME_ROOT}/${LIST_PAGES[work.list]}`,
  );
  return (
    <HomeList
      list={useHomeList(work.list, { [work.scope]: link.id })}
      kind={work.list}
      page={label.toLowerCase()}
      labelledBy={labelledBy}
      emptyIcon={<Icon aria-hidden />}
      adds={work.list === "projects" ? "project" : "task"}
      before={before}
      after={after}
    />
  );
}

/**
 * A record's own page: the crumb, then the title with the record's actions at its right
 * end, over one scroller: the record body at full width (its status and fields one
 * wrapping row of facts), its work's toolbar and table where it has work, then its
 * costs and History. A decision's page shows its options with their work. A row of the
 * work opens in the panel beside the scroller.
 */
export function RecordPage({ link }: { link: RecordLink }) {
  const query = useRecord(link);
  const record = shownRecord(query);
  const page = useRef<HTMLDivElement>(null);
  const title = useRef<HTMLHeadingElement>(null);
  const titleId = useId();
  useKeepFocusIn(page, title);
  const [picked, setPicked] = usePicked(link.id);
  const shown = record?.id;
  useEffect(() => {
    if (shown) title.current?.focus({ preventScroll: true });
  }, [shown]);

  const kind = link.kind;
  const work = WORK[kind];
  const body = record ? (
    <RecordBody
      record={record}
      frame="page"
      picked={picked}
      onPick={setPicked}
      history={false}
      omitLists={record.lists
        .map((l) => l.key)
        .filter((key) => work && !work.shows(key))}
    />
  ) : query.isError && isNotFound(query.error) ? (
    <RecordNotFound kind={kind} />
  ) : query.isError ? (
    <PageError
      error={query.error}
      fallback={W["state.error"]}
      onRetry={() => void query.refetch()}
    />
  ) : (
    <PageLoading quiet label={W["state.loading_name"]} />
  );
  const after = record && (
    <div className="mt-5 flex flex-col gap-5 empty:hidden">
      {(kind === "decision" || kind === "project") && (
        <CostLines itemId={record.id} />
      )}
      <RecordHistory record={record} />
    </div>
  );

  return (
    <div
      ref={page}
      className="flex min-h-0 min-w-0 flex-1 flex-col bg-background"
    >
      <HomeHeader
        crumb={
          <>
            {W[listWordKey(kind)]}
            {record?.crumbs.map((crumb) => (
              <Fragment key={crumb.link.id}>
                {W["record.crumb"]}
                <RecordLinkText link={crumb.link}>{crumb.words}</RecordLinkText>
              </Fragment>
            ))}
          </>
        }
        mark={record && <RecordMark record={record} />}
        title={record?.title}
        titleRef={title}
        titleId={titleId}
        right={
          record && (
            <div className="ml-auto shrink-0">
              <RecordActions
                record={{
                  ...record,
                  actions: record.actions.filter((a) => a.key !== work?.adds),
                }}
                picked={picked}
              />
            </div>
          )
        }
      />
      {record && work ? (
        <RecordWork
          link={link}
          work={work}
          labelledBy={titleId}
          before={body}
          after={after}
        />
      ) : (
        <HomeBody>
          <div className="min-h-0 min-w-0 flex-1 overflow-y-auto px-6 pb-20">
            {body}
            {after}
          </div>
        </HomeBody>
      )}
    </div>
  );
}
