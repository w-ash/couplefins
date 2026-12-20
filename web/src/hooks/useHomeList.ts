import { keepPreviousData, useInfiniteQuery } from "@tanstack/react-query";
import { useCallback, useMemo } from "react";
import { getGetHomeListQueryKey, getHomeList } from "@/api/generated/home/home";
import type {
  GetHomeListParams,
  ListKind,
  ListResponse,
} from "@/api/generated/model";
import { useEditSearchParams } from "./useSearchParam";

/** A list's records beside another: a project's, a party's, a place's or a phase's work. */
export type ListScope = Pick<
  GetHomeListParams,
  "project" | "party" | "place" | "phase"
>;

/** Ends an infinite list's key, so no plain query of the same read shares its entry. */
const PAGES = "pages";

/** The list read's params from the URL, and the scope. */
function paramsOf(search: URLSearchParams, scope?: ListScope) {
  const params: GetHomeListParams = { ...scope };
  for (const key of ["view", "q", "sort", "group"] as const) {
    const value = search.get(key);
    if (value) params[key] = value;
  }
  const filter = search.getAll("filter");
  if (filter.length) params.filter = filter;
  return params;
}

/**
 * A Home list read, page by page, as the URL asks for it: its view, search, filters,
 * sort and grouping; with `plain`, a list beside the page's own, as the server orders
 * it. It gives the loaded pages as one read (their rows joined, the last
 * page's cursor) and keeps the last read on screen while a new one loads. A refetch
 * reads every loaded page again.
 */
export function useHomeList(
  kind: ListKind,
  scope?: ListScope,
  { plain = false }: { plain?: boolean } = {},
) {
  const [search] = useEditSearchParams();
  const params = plain ? { ...scope } : paramsOf(search, scope);
  const query = useInfiniteQuery({
    queryKey: [...getGetHomeListQueryKey(kind, params), PAGES],
    queryFn: ({ pageParam, signal }) =>
      getHomeList(kind, pageParam ? { ...params, cursor: pageParam } : params, {
        signal,
      }),
    initialPageParam: null as string | null,
    getNextPageParam: (last: ListResponse) => last.next_cursor,
    placeholderData: keepPreviousData,
  });

  const pages = query.data?.pages;
  const read = useMemo<ListResponse | undefined>(() => {
    if (!pages?.length) return undefined;
    const last = pages[pages.length - 1];
    return {
      ...last,
      rows: pages.flatMap((p) => p.rows),
    };
  }, [pages]);

  const { fetchNextPage, refetch: refetchAll } = query;
  const loadMore = useCallback(() => void fetchNextPage(), [fetchNextPage]);
  const refetch = useCallback(() => void refetchAll(), [refetchAll]);
  const loadMoreError = query.isFetchNextPageError ? query.error : undefined;
  return {
    read,
    /** A change of what the list shows is loading; the last read stays. */
    changing: query.isPlaceholderData && query.isFetching,
    error: loadMoreError ? undefined : (query.error ?? undefined),
    refetch,
    loadMore,
    loadingMore: query.isFetchingNextPage,
    loadMoreError,
  };
}
