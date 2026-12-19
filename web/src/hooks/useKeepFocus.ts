import { type RefObject, useEffect, useLayoutEffect, useRef } from "react";

const FOCUSABLE = "a[href], button:not(:disabled)";
const ROW = "data-keep-focus";
/** The event a row's key rides on when that row must show to take focus back. */
const REVEAL = "keep-focus:reveal";

/** Rows that held focus as they unmounted, by key: the words of the control. */
const pending = new Map<string, string>();
/** The row control focused last outside a dialog, which a dialog returns focus to. */
let opener: { key: string; words: string } | null = null;

function words(element: Element): string {
  return element.textContent?.trim() ?? "";
}

function rowOf(key: string): HTMLElement | null {
  return document.querySelector<HTMLElement>(`[${ROW}="${CSS.escape(key)}"]`);
}

/** Focuses the control a row held, in the row's new place, without a scroll. */
function restore(key: string) {
  const was = pending.get(key);
  pending.delete(key);
  if (was === undefined) return;
  let row = rowOf(key);
  if (!row) {
    // The row may be behind a fold; a list that holds it opens.
    window.dispatchEvent(new CustomEvent(REVEAL, { detail: key }));
    row = rowOf(key);
  }
  const controls = [...(row?.querySelectorAll<HTMLElement>(FOCUSABLE) ?? [])];
  (controls.find((c) => words(c) === was) ?? controls[0])?.focus({
    preventScroll: true,
  });
}

function track(event: FocusEvent) {
  const target = event.target;
  if (!(target instanceof Element) || target.closest("dialog")) return;
  const row = target.closest(`[${ROW}]`);
  opener = row
    ? { key: row.getAttribute(ROW) as string, words: words(target) }
    : null;
}

/** A dialog closed: rows that lost its opener meanwhile take focus back. */
function afterDialog(event: Event) {
  if (!(event.target instanceof HTMLDialogElement)) return;
  const focused = document.activeElement;
  if (focused && focused !== document.body) {
    pending.clear();
    return;
  }
  for (const key of [...pending.keys()]) restore(key);
}

let listening = false;
function listen() {
  if (listening) return;
  listening = true;
  document.addEventListener("focusin", track);
  document.addEventListener("close", afterDialog, true);
}

/**
 * Keeps focus in a row that remounts elsewhere, as when it moves to another list: the
 * new row's control with the same words takes focus, else its first control. When a
 * dialog opened from the row is open as it moves, that happens as the dialog closes.
 * Focus does not scroll the page.
 */
export function useKeepFocus<E extends HTMLElement>(key: string) {
  const ref = useRef<E>(null);
  useLayoutEffect(() => {
    const row = ref.current;
    if (!row) return;
    listen();
    row.setAttribute(ROW, key);
    return () => {
      const focused = document.activeElement;
      if (focused && row.contains(focused)) {
        pending.set(key, words(focused));
        // After the commit, when the row's new place is drawn.
        queueMicrotask(() => restore(key));
      } else if (
        opener?.key === key &&
        document.querySelector("dialog[open]")
      ) {
        pending.set(key, opener.words);
      }
    };
  }, [key]);
  return ref;
}

/** Calls `reveal` when a row that must take focus back is among `hidden`, unshown. */
export function useRevealForFocus(hidden: string[], reveal: () => void) {
  const latest = useRef({ hidden, reveal });
  useLayoutEffect(() => {
    latest.current = { hidden, reveal };
  });
  useLayoutEffect(() => {
    const onReveal = (event: Event) => {
      const key = (event as CustomEvent<string>).detail;
      if (latest.current.hidden.includes(key)) latest.current.reveal();
    };
    window.addEventListener(REVEAL, onReveal);
    return () => window.removeEventListener(REVEAL, onReveal);
  }, []);
}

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
