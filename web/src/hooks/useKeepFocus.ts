import { type RefObject, useEffect } from "react";

/** Marks a box whose focus a keeper holds; an outer keeper leaves focus inside it alone. */
const KEEPER = "data-keeps-focus";

/** The first, or the last, element in `node` (itself included) that matches `selector`. */
function match(node: Node, selector: string, end: "first" | "last") {
  if (!(node instanceof Element)) return null;
  if (node.matches(selector)) return node as HTMLElement;
  const all = node.querySelectorAll<HTMLElement>(selector);
  return (end === "first" ? all[0] : all[all.length - 1]) ?? null;
}

/**
 * The control matching `near` closest to where `gone` was taken out: in the next
 * neighbours first, then the previous ones, at the level it left from and then each
 * level up to `root`.
 */
function neighbour(
  records: MutationRecord[],
  gone: Element,
  near: string,
  root: Element,
): HTMLElement | null {
  const out = records.find((r) =>
    [...r.removedNodes].some((n) => n === gone || n.contains(gone)),
  );
  if (!out) return null;
  let next = out.nextSibling;
  let previous = out.previousSibling;
  let level: Node | null = out.target;
  while (true) {
    for (let n = next; n; n = n.nextSibling) {
      const hit = match(n, near, "first");
      if (hit?.isConnected) return hit;
    }
    for (let n = previous; n; n = n.previousSibling) {
      const hit = match(n, near, "last");
      if (hit?.isConnected) return hit;
    }
    if (!level || level === root) return null;
    next = level.nextSibling;
    previous = level.previousSibling;
    level = level.parentNode;
  }
}

/**
 * Keeps focus in a record or a list that stays while its controls change. When the
 * control that held focus inside `box` leaves the page (an answer pair once answered, a
 * row taken away, a dialog's trigger gone after a save), or a dialog closes with nowhere
 * to return focus, focus goes, without a scroll, to the control matching `near` closest
 * to where it was (the next row's title, else the previous row's), else to `fallback`
 * (the record's title, the list's heading). An open dialog keeps its own focus, and a
 * keeper inside `box` keeps focus inside its own box.
 */
export function useKeepFocusIn(
  box: RefObject<HTMLElement | null>,
  fallback: RefObject<HTMLElement | null>,
  near?: string,
) {
  useEffect(() => {
    const root = box.current;
    if (!root) return;
    root.setAttribute(KEEPER, "");
    let last: Element | null = null;
    let target: HTMLElement | null = null;
    const lost = () => {
      const focused = document.activeElement;
      return !focused || focused === document.body;
    };
    const take = () => {
      const to = target?.isConnected ? target : fallback.current;
      target = null;
      to?.focus({ preventScroll: true });
    };
    const onFocusIn = (e: FocusEvent) => {
      const el = e.target instanceof Element ? e.target : null;
      // Focus in a dialog leaves its trigger as the control to keep.
      if (el?.closest("dialog")) return;
      last = el?.closest(`[${KEEPER}]`) === root ? el : null;
    };
    const onClose = () => queueMicrotask(() => lost() && take());
    const observer = new MutationObserver((records) => {
      if (!last || last.isConnected) return;
      target = near ? neighbour(records, last, near, root) : null;
      last = null;
      if (root.querySelector("dialog[open]")) return;
      if (lost()) take();
    });
    root.addEventListener("focusin", onFocusIn);
    root.addEventListener("close", onClose, true);
    observer.observe(root, { childList: true, subtree: true });
    return () => {
      root.removeAttribute(KEEPER);
      root.removeEventListener("focusin", onFocusIn);
      root.removeEventListener("close", onClose, true);
      observer.disconnect();
    };
  }, [box, fallback, near]);
}
