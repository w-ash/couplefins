import { useEffect } from "react";
import { useLocation } from "react-router";

/** Scroll to the element the URL's hash names, once `ready` says the page above it is drawn. */
export function useScrollToHash(ready = true) {
  const { hash } = useLocation();
  useEffect(() => {
    if (!ready || !hash) return;
    document
      .getElementById(hash.slice(1))
      ?.scrollIntoView?.({ block: "start" });
  }, [hash, ready]);
}
