import { keepPreviousData } from "@tanstack/react-query";
import { useId, useMemo } from "react";
import { Link } from "react-router";
import { useGetNeedsYou } from "@/api/generated/home/home";
import type {
  GroupOut,
  ListKind,
  ListResponse,
  MoreOut,
  NeedsYouResponse,
  SectionOut,
  SectionOutKey,
} from "@/api/generated/model";
import { ExpandChevron } from "@/components/ExpandChevron";
import { MainScroll } from "@/components/home/phone/MainScroll";
import { PhoneSearch } from "@/components/home/phone/PhoneSearch";
import { TOUCH_ROW } from "@/components/home/record/RecordRow";
import {
  listPath,
  OpenRecord,
  useOpenPage,
} from "@/components/home/record/record";
import { useIsMobile } from "@/hooks/useIsMobile";
import { useSearchParam } from "@/hooks/useSearchParam";
import { W } from "@/lib/home-words";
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

/** The sections the phone lists under "Also", each one row that opens its page. */
const ALSO: Partial<Record<SectionOutKey, ListKind>> = {
  captures_to_file: "captures",
  agent_changes: "review",
};

/** The phone's "Also": one row per section sent, its title and count, to its page. */
function Also({ sections }: { sections: SectionOut[] }) {
  const rows = sections.flatMap((section) => {
    const list = ALSO[section.key];
    return list ? [{ section, list }] : [];
  });
  if (rows.length === 0) return null;
  return (
    <>
      <h2 className="px-4 pt-3.5 pb-1.5 text-xs font-bold uppercase tracking-wider text-muted-foreground">
        {W["phone.also"]}
      </h2>
      <ul>
        {rows.map(({ section: s, list }) => (
          <li key={s.key}>
            <Link
              to={listPath(list, {})}
              className={`${TOUCH_ROW} text-base font-medium text-foreground active:bg-muted/50 focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-ring`}
            >
              <span className="min-w-0 flex-1 truncate">{s.title}</span>
              <span className="text-sm tabular-nums text-muted-foreground">
                {s.count}
              </span>
              <ExpandChevron expanded={false} />
            </Link>
          </li>
        ))}
      </ul>
    </>
  );
}

/**
 * What needs the reader now, in four groups of one table, searchable. A group with more
 * than it shows ends in a link to them all. On the phone To do and To decide are the
 * list, and the other sections are rows under "Also".
 */
export function NeedsYouPage() {
  const { label, icon: Icon } = pageRoute(NEEDS_YOU_ROUTE);
  const headingId = useId();
  const phone = useIsMobile();
  const [q] = useSearchParam("q");
  const query = useGetNeedsYou(q ? { q } : undefined, {
    query: { placeholderData: keepPreviousData },
  });
  const data = query.data;
  const read = useMemo(
    () =>
      data &&
      needsList(
        phone
          ? { ...data, sections: data.sections.filter((s) => !(s.key in ALSO)) }
          : data,
      ),
    [data, phone],
  );
  const more = new Map<string, MoreOut | null>(
    data?.sections.map((s) => [s.key, s.more]),
  );
  return (
    <OpenRecord value={useOpenPage(label)}>
      <MainScroll ready={!!read} />
      <HomeHeader
        titleId={headingId}
        title={label}
        right={phone && <PhoneSearch page={label.toLowerCase()} />}
      />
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
        after={phone && data && <Also sections={data.sections} />}
      />
    </OpenRecord>
  );
}
