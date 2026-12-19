import { type RefObject, useEffect, useRef } from "react";

/** Input types that take no typed text. */
const NOT_TEXT = new Set([
  "button",
  "checkbox",
  "color",
  "file",
  "image",
  "radio",
  "range",
  "reset",
  "submit",
]);

/** Whether `target` takes typed text: a text input, a textarea, a select, or editable content. */
export function isTextField(target: EventTarget | null): boolean {
  if (target instanceof HTMLInputElement) return !NOT_TEXT.has(target.type);
  return (
    target instanceof HTMLTextAreaElement ||
    target instanceof HTMLSelectElement ||
    (target instanceof HTMLElement &&
      !!target.closest('[contenteditable]:not([contenteditable="false"])'))
  );
}

/**
 * Register a keyboard shortcut on the window.
 *
 * `keys` is an array like `["cmd", "k"]`. "cmd" matches Meta on Mac, Ctrl elsewhere;
 * "shift" and "alt" match those keys, and a chord with "cmd" does not match while
 * Shift or Alt is held but not named. With `scope`, it acts only while the key's target
 * is inside that element. Unless `inFields`, it does not act while the target takes
 * typed text (`isTextField`). While a modal dialog is open it does not act, unless its
 * `scope` is inside that dialog.
 */
export function useKeyboardShortcut(
  keys: string[],
  callback: () => void,
  {
    enabled = true,
    scope,
    inFields = false,
  }: {
    enabled?: boolean;
    scope?: RefObject<HTMLElement | null>;
    inFields?: boolean;
  } = {},
) {
  const keysRef = useRef(keys);
  keysRef.current = keys;
  const callbackRef = useRef(callback);
  callbackRef.current = callback;

  useEffect(() => {
    if (!enabled) return;

    function handler(e: KeyboardEvent) {
      if (!inFields && isTextField(e.target)) return;
      const target = e.target instanceof Node ? e.target : null;
      if (scope && !(target && scope.current?.contains(target))) return;
      const dialog = document.querySelector("dialog[open]");
      if (dialog && !(scope?.current && dialog.contains(scope.current))) return;
      const keys = keysRef.current;
      const chord = keys.includes("cmd") || keys.includes("ctrl");
      if (
        chord &&
        ((e.shiftKey && !keys.includes("shift")) ||
          (e.altKey && !keys.includes("alt")))
      )
        return;
      const match = keys.every((key) => {
        if (key === "cmd" || key === "ctrl") {
          return e.metaKey || e.ctrlKey;
        }
        if (key === "shift") return e.shiftKey;
        if (key === "alt") return e.altKey;
        return e.key.toLowerCase() === key.toLowerCase();
      });
      if (match) {
        e.preventDefault();
        callbackRef.current();
      }
    }

    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [enabled, scope, inFields]);
}
