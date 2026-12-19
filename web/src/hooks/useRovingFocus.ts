import {
  type KeyboardEvent,
  type RefObject,
  useCallback,
  useLayoutEffect,
} from "react";

/**
 * Moves focus among the items `itemSelector` finds in `container`, which hold one Tab
 * stop: the item last focused, else the first. Up and Down move (wrapping at the ends
 * with `wrap`), Home and End go to the ends, and with `typeahead` a letter goes to
 * the next item whose words start with it. Disabled items are skipped.
 * Returns the `onKeyDown` for the container.
 */
export function useRovingFocus(
  container: RefObject<HTMLElement | null>,
  itemSelector: string,
  {
    wrap = true,
    typeahead = false,
  }: {
    wrap?: boolean;
    typeahead?: boolean;
  } = {},
): (e: KeyboardEvent<HTMLElement>) => void {
  const items = useCallback(
    () =>
      [
        ...(container.current?.querySelectorAll<HTMLElement>(itemSelector) ??
          []),
      ].filter((el) => !el.matches(":disabled")),
    [container, itemSelector],
  );

  // Runs after every render, since items come and go with the caller's state.
  useLayoutEffect(() => {
    const root = container.current;
    if (!root) return;
    const settle = (stop?: HTMLElement) => {
      const all = items();
      const keep = stop ?? all.find((el) => el.tabIndex === 0) ?? all[0];
      for (const el of all) el.tabIndex = el === keep ? 0 : -1;
    };
    settle();
    const onFocusIn = (e: FocusEvent) => {
      const hit = items().find((el) => el === e.target);
      if (hit) settle(hit);
    };
    root.addEventListener("focusin", onFocusIn);
    return () => root.removeEventListener("focusin", onFocusIn);
  });

  return useCallback(
    (e: KeyboardEvent<HTMLElement>) => {
      const all = items();
      const count = all.length;
      if (count === 0) return;
      const at = all.indexOf(document.activeElement as HTMLElement);
      const last = count - 1;
      let to: number | undefined;
      if (e.key === "ArrowDown") to = at === last ? (wrap ? 0 : last) : at + 1;
      else if (e.key === "ArrowUp")
        to = at < 0 ? last : at === 0 ? (wrap ? last : 0) : at - 1;
      else if (e.key === "Home") to = 0;
      else if (e.key === "End") to = last;
      else if (
        typeahead &&
        e.key.length === 1 &&
        /\S/.test(e.key) &&
        !e.ctrlKey &&
        !e.metaKey &&
        !e.altKey
      ) {
        const letter = e.key.toLowerCase();
        for (let step = 1; step <= count && to === undefined; step++) {
          const i = (at + step + count) % count;
          const words = all[i].textContent?.trim().toLowerCase() ?? "";
          if (words.startsWith(letter)) to = i;
        }
      }
      if (to === undefined) return;
      e.preventDefault();
      all[to].focus();
    },
    [items, wrap, typeahead],
  );
}
