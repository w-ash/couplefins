import { useGetHomeCounts } from "@/api/generated/home/home";

/**
 * The Needs you badge's figure: what the counts read says needs the reader's attention.
 * Null while it loads, at zero, or after a failure, so the menu shows nothing.
 */
export function useNeedsYouCount({
  enabled,
}: {
  enabled: boolean;
}): number | null {
  const { data } = useGetHomeCounts({ query: { enabled } });
  const needs = data?.find((c) => c.page === "needs_you" && c.attention);
  return needs?.count ?? null;
}
