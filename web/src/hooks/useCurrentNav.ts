import { useLocation } from "react-router";
import {
  CHAT_ROUTE,
  currentRoute,
  SETTINGS_ROUTE,
  tierOf,
} from "@/lib/navigation";

/** The tier the current page is in, and the path of the menu entry that holds it. */
export function useCurrentNav() {
  const { pathname } = useLocation();
  const tier = tierOf(pathname);
  const active = currentRoute(
    [...tier.routes, SETTINGS_ROUTE, CHAT_ROUTE],
    pathname,
  )?.to;
  return { tier, active };
}
