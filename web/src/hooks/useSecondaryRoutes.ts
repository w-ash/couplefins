import { useHealthCheck } from "@/api/generated/health/health";
import { type NavRoute, visibleSecondaryRoutes } from "@/lib/navigation";

/** The sidebar's and the More sheet's secondary routes, per the health check. */
export function useSecondaryRoutes(): NavRoute[] {
  const { data } = useHealthCheck();
  const trackerOpen = data?.status === 200 && data.data.tracker_open;
  return visibleSecondaryRoutes(trackerOpen);
}
