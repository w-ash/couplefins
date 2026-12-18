import { useMediaQuery } from "./useMediaQuery";

// The layout's md breakpoint: below it, the phone tabs replace the sidebar and the chat panel.
const MOBILE_QUERY = "(max-width: 767px)";

/** Whether the window shows the phone layout. */
export function useIsMobile() {
  return useMediaQuery(MOBILE_QUERY);
}
