import { Check } from "lucide-react";
import { useUpdateItem } from "@/api/generated/home/home";
import type { ItemStatus } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { FormError } from "@/components/form";
import { useSaved } from "@/lib/query-keys";

export interface Doable {
  id: string;
  title: string;
  status: ItemStatus;
}

/** Marks an open task done in one tap, with the default why; `onDone` hears of it. */
export function DoneButton({
  item,
  onDone,
}: {
  item: Doable;
  onDone?: (item: Doable) => void;
}) {
  const update = useUpdateItem(useSaved("home", () => onDone?.(item)));
  return (
    <span className="flex flex-col items-end gap-1">
      <Button
        size="sm"
        variant="secondary"
        icon={<Check className="size-4" />}
        loading={update.isPending}
        aria-label={`Done: ${item.title}`}
        onClick={() =>
          update.mutate({
            itemId: item.id,
            data: {
              changes: { status: "done" },
              expect: { status: item.status },
              why: "Marked done on the Home page",
            },
          })
        }
      >
        Done
      </Button>
      <FormError error={update.error} fallback="Could not mark it done" />
    </span>
  );
}
