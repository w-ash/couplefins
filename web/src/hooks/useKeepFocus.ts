import { type RefObject, useEffect } from "react";

/**
 * Keeps focus in a record that stays while its controls change: when the control that
 * held focus inside `box` leaves the page (an answer pair once answered, a dialog's
 * trigger gone after a save), or a dialog closes with nowhere to return focus, focus
 * goes to `fallback`, the record's title, without a scroll. An open dialog keeps its
 * own focus.
 */
export function useKeepFocusIn(
  box: RefObject<HTMLElement | null>,
  fallback: RefObject<HTMLElement | null>,
) {
  useEffect(() => {
    const root = box.current;
    if (!root) return;
    let last: Element | null = null;
    const lost = () => {
      const focused = document.activeElement;
      return !focused || focused === document.body;
    };
    const take = () => fallback.current?.focus({ preventScroll: true });
    const onFocusIn = (e: FocusEvent) => {
      last = e.target instanceof Element ? e.target : null;
    };
    const onClose = () => queueMicrotask(() => lost() && take());
    const observer = new MutationObserver(() => {
      if (!last || last.isConnected || root.querySelector("dialog[open]")) {
        return;
      }
      last = null;
      if (lost()) take();
    });
    root.addEventListener("focusin", onFocusIn);
    root.addEventListener("close", onClose, true);
    observer.observe(root, { childList: true, subtree: true });
    return () => {
      root.removeEventListener("focusin", onFocusIn);
      root.removeEventListener("close", onClose, true);
      observer.disconnect();
    };
  }, [box, fallback]);
}
