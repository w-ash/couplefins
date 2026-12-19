import { Fragment, type ReactNode, useEffect, useRef } from "react";
import type { LinkKind } from "@/api/generated/model";
import { CostLines } from "@/components/home/PlanFigures";
import { PageError, PageLoading } from "@/components/PageStates";
import { useKeepFocusIn } from "@/hooks/useKeepFocus";
import { W } from "@/lib/home-words";
import { RecordActions } from "./RecordActions";
import { RecordBody, RecordMark, usePicked } from "./RecordBody";
import { RecordLinkText } from "./RecordLinkText";
import { isNotFound, RecordNotFound, shownRecord } from "./RecordMissing";
import { listWordKey, type RecordLink, useRecord } from "./record";
import { RecordWriteProvider } from "./useRecordWrite";

/** Whether a page shows a related list, or leaves it to the page's work. */
function shownOnPage(kind: LinkKind, key: string): boolean {
  if (kind === "project") return key !== "steps";
  if (kind === "phase") return key !== "projects";
  if (kind === "party") return key === "members";
  if (kind === "place") return key === "inside";
  return true;
}

/**
 * A record's own page: the crumb, then the title with the record's actions at its right
 * end, over one scroller holding the record body at full width (its status and fields
 * one wrapping row of facts), then `work`: the record's table, where it has one. A
 * decision's page shows its options with their work, then its costs.
 */
export function RecordPage({
  link,
  work,
}: {
  link: RecordLink;
  /** The record's work, as its table; left out where the kind has none. */
  work?: ReactNode;
}) {
  const query = useRecord(link);
  const record = shownRecord(query);
  const page = useRef<HTMLDivElement>(null);
  const title = useRef<HTMLHeadingElement>(null);
  useKeepFocusIn(page, title);
  const [picked, setPicked] = usePicked(link.id);
  const shown = record?.id;
  useEffect(() => {
    if (shown) title.current?.focus({ preventScroll: true });
  }, [shown]);

  const kind = link.kind;
  const costs =
    record && (kind === "decision" || kind === "project") ? (
      <CostLines itemId={record.id} />
    ) : null;

  return (
    <RecordWriteProvider>
      <div
        ref={page}
        className="flex h-full min-w-0 flex-1 flex-col bg-background"
      >
        <header className="px-6 pt-3.5 pb-2.5">
          <nav
            aria-label={W["shell.crumb_name"]}
            className="h-4 text-xs leading-4 text-muted-foreground"
          >
            {W[listWordKey(kind)]}
            {record?.crumbs.map((crumb) => (
              <Fragment key={crumb.link.id}>
                {W["record.crumb"]}
                <RecordLinkText link={crumb.link}>{crumb.words}</RecordLinkText>
              </Fragment>
            ))}
          </nav>
          <div className="mt-0.5 flex min-h-9 items-center gap-3">
            {record && (
              <>
                <RecordMark record={record} />
                <h1
                  ref={title}
                  tabIndex={-1}
                  className="min-w-0 text-2xl font-semibold break-words text-foreground outline-none"
                >
                  {record.title}
                </h1>
                <div className="ml-auto shrink-0">
                  <RecordActions record={record} picked={picked} />
                </div>
              </>
            )}
          </div>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto px-6 pb-20">
          {record ? (
            <RecordBody
              record={record}
              frame="page"
              picked={picked}
              onPick={setPicked}
              omitLists={record.lists
                .map((l) => l.key)
                .filter((key) => !shownOnPage(kind, key))}
              work={
                work || costs ? (
                  <div className="flex flex-col gap-5">
                    {work}
                    {costs}
                  </div>
                ) : undefined
              }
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
          )}
        </div>
      </div>
    </RecordWriteProvider>
  );
}
