import { useEffect, useState } from "react";

// The layout's md breakpoint: below it, the phone tabs replace the sidebar and the chat panel.
const MOBILE_QUERY = "(max-width: 767px)";

/** Whether the window shows the phone layout. */
export function useIsMobile() {
  const [isMobile, setIsMobile] = useState(
    () => window.matchMedia(MOBILE_QUERY).matches,
  );

  useEffect(() => {
    const mql = window.matchMedia(MOBILE_QUERY);
    const handler = (e: MediaQueryListEvent) => setIsMobile(e.matches);
    mql.addEventListener("change", handler);
    return () => mql.removeEventListener("change", handler);
  }, []);

  return isMobile;
}
