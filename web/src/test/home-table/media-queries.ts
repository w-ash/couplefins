import { vi } from "vitest";

/**
 * Answers every `matchMedia` query with `answer(query)`, and tells the listeners when
 * `change` gives a new answer. Undo it with `vi.restoreAllMocks()`.
 */
export function mockMediaQueries(answer: (query: string) => boolean) {
  let current = answer;
  const listeners = new Set<() => void>();
  vi.spyOn(window, "matchMedia").mockImplementation(
    (query: string) =>
      ({
        get matches() {
          return current(query);
        },
        media: query,
        addEventListener: (_: string, l: () => void) => listeners.add(l),
        removeEventListener: (_: string, l: () => void) => listeners.delete(l),
      }) as unknown as MediaQueryList,
  );
  return {
    listeners,
    change(next: (query: string) => boolean) {
      current = next;
      for (const l of listeners) l();
    },
  };
}
