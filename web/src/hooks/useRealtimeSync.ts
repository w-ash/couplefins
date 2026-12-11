import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { subscribe } from "@/lib/event-source";
import { invalidateEntity } from "@/lib/query-keys";

/** Refetch what each server change event names. */
export function useRealtimeSync(): void {
  const queryClient = useQueryClient();

  useEffect(
    () =>
      subscribe((data) => {
        if (typeof data.entity === "string") {
          invalidateEntity(queryClient, data.entity);
        }
      }),
    [queryClient],
  );
}
