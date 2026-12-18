import { useEffect } from "react";
import { useLocation } from "react-router";
import {
  CHAT_ROUTE,
  currentRoute,
  lastTier,
  rememberTier,
  SETTINGS_ROUTE,
  tierOf,
} from "@/lib/navigation";

/**
 * The tier the current page is in, and the path of the menu entry that holds it. A page in
 * neither tier (Settings, Ask) keeps the tier the reader was last in.
 */
export function useCurrentNav() {
  const { pathname } = useLocation();
  const own = tierOf(pathname);
  useEffect(() => {
    if (own) rememberTier(own);
  }, [own]);
  const tier = own ?? lastTier();
  const active = currentRoute(
    [...tier.routes, SETTINGS_ROUTE, CHAT_ROUTE],
    pathname,
  )?.to;
  return { tier, active };
}
