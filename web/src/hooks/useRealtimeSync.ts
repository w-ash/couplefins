import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { subscribe } from "@/lib/event-source";
import { type HomeTouched, invalidateEntity } from "@/lib/query-keys";

function strings(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((v): v is string => typeof v === "string")
    : [];
}

/** The kinds and ids a home event names; empty when it names none. */
export function parseTouched(data: Record<string, unknown>): HomeTouched {
  return { kinds: strings(data.kinds), ids: strings(data.ids) };
}

/** How long a home event waits for the rest of its burst before the page refetches. */
export const HOME_WINDOW_MS = 300;

/**
 * Refetch what each server change event names. Home events merge: the first starts a
 * window, and one invalidation runs when it closes, so a long agent run refreshes the
 * page once or twice. Other entities refetch at once. Invalidated queries keep their
 * data while they refetch, so the page updates in place.
 */
export function useRealtimeSync(): void {
  const queryClient = useQueryClient();

  useEffect(() => {
    let window: ReturnType<typeof setTimeout> | undefined;
    const unsubscribe = subscribe((data) => {
      if (typeof data.entity !== "string") return;
      if (data.entity !== "home") {
        invalidateEntity(queryClient, data.entity);
      } else if (window === undefined) {
        window = setTimeout(() => {
          window = undefined;
          invalidateEntity(queryClient, "home");
        }, HOME_WINDOW_MS);
      }
    });
    return () => {
      unsubscribe();
      if (window !== undefined) {
        clearTimeout(window);
        invalidateEntity(queryClient, "home");
      }
    };
  }, [queryClient]);
}
