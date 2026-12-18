import { useEffect } from "react";
import { useLocation } from "react-router";

/** Scroll to the element with this id, its top at the top of the view. */
export function scrollToId(id: string) {
  document.getElementById(id)?.scrollIntoView?.({ block: "start" });
}

/** Scroll to the element the URL's hash names, once `ready` says the page above it is drawn. */
export function useScrollToHash(ready = true) {
  const { hash } = useLocation();
  useEffect(() => {
    if (!ready || !hash) return;
    scrollToId(hash.slice(1));
  }, [hash, ready]);
}
