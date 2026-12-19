import { useEffect } from "react";
import { useLocation } from "react-router";
import { backgroundOf } from "@/hooks/useSearchParam";
import {
  CHAT_ROUTE,
  currentRoute,
  lastTier,
  menuPath,
  rememberTier,
  SETTINGS_ROUTE,
  tierOf,
} from "@/lib/navigation";

/**
 * The tier the current page is in, and the path of the menu entry that holds it. Under
 * a record panel the page is the list beneath it. A page in neither tier (Settings,
 * Ask) keeps the tier the reader was last in.
 */
export function useCurrentNav() {
  const location = useLocation();
  const pathname = menuPath((backgroundOf(location) ?? location).pathname);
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
