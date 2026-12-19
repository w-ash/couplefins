import { keepPreviousData } from "@tanstack/react-query";
import { useId, useMemo } from "react";
import { Link } from "react-router";
import { useGetNeedsYou } from "@/api/generated/home/home";
import type {
  GroupOut,
  ListResponse,
  MoreOut,
  NeedsYouResponse,
} from "@/api/generated/model";
import { listPath } from "@/components/home/record/record";
import { useSearchParam } from "@/hooks/useSearchParam";
import { homeLinkClass } from "@/lib/input-styles";
import { NEEDS_YOU_ROUTE } from "@/lib/navigation";
import { HomeHeader } from "./HomeHeader";
import { HomeList } from "./HomeList";
import { pageRoute } from "./ListPage";

/**
 * The Needs you read as the list read a table takes: each section a group of its own
 * rows, under its title, count and color; no views, sorts, groupings or filters.
 */
export function needsList(read: NeedsYouResponse): ListResponse {
  return {
    kind: "tasks",
    view: "",
    q: read.q,
    sort: "",
    group: "section",
    columns: read.columns,
    groups: read.sections.map(
      (s): GroupOut => ({
        key: s.key,
        label: s.title,
        parent_key: null,
        count: s.count,
        color: s.color,
        meta: s.meta,
        progress: null,
        is_now: false,
        folded: false,
        add_label: null,
        add_defaults: {},
        add_allowed: false,
      }),
    ),
    rows: read.sections.flatMap((s) =>
      s.rows.map((row) => ({ ...row, group_key: s.key })),
    ),
    total: null,
    next_cursor: null,
    controls: { views: [], sorts: [], group_bys: [], filters: [] },
    is_order: true,
    sorted_words: null,
    empty: read.empty,
  };
}

/**
 * What needs the reader now, in four groups of one table, searchable. A group with more
 * than it shows ends in a link to them all.
 */
export function NeedsYouPage() {
  const { label, icon: Icon } = pageRoute(NEEDS_YOU_ROUTE);
  const headingId = useId();
  const [q] = useSearchParam("q");
  const query = useGetNeedsYou(q ? { q } : undefined, {
    query: { placeholderData: keepPreviousData },
  });
  const data = query.data;
  const read = useMemo(() => data && needsList(data), [data]);
  const more = new Map<string, MoreOut | null>(
    data?.sections.map((s) => [s.key, s.more]),
  );
  return (
    <>
      <HomeHeader titleId={headingId} title={label} />
      <HomeList
        list={{
          read,
          changing: query.isPlaceholderData && query.isFetching,
          error: query.error ?? undefined,
          refetch: () => void query.refetch(),
        }}
        kind="needs_you"
        page={label.toLowerCase()}
        labelledBy={headingId}
        emptyIcon={<Icon aria-hidden />}
        controls={["search"]}
        note={data?.imported}
        groupFoot={(group) => {
          const link = more.get(group.key);
          return (
            link && (
              <Link
                to={listPath(link.list, link.query as Record<string, string>)}
                className={homeLinkClass}
              >
                {link.label}
              </Link>
            )
          );
        }}
      />
    </>
  );
}
