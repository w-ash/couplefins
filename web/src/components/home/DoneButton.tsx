import { Check } from "lucide-react";
import { undoDone, useUpdateItem } from "@/api/generated/home/home";
import type { ItemStatus } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { FormError } from "@/components/form";
import { useUndoToast } from "@/components/UndoToast";
import { STATUS_LABELS } from "@/lib/home";
import { useInvalidate, useSaved } from "@/lib/query-keys";

interface Doable {
  id: string;
  title: string;
  status: ItemStatus;
}

/**
 * Marks an open task done in one tap, with the default why, and shows a toast with an
 * Undo that opens it again while it is done.
 */
export function DoneButton({ item }: { item: Doable }) {
  const invalidate = useInvalidate("home");
  const toast = useUndoToast();
  const undo = async () => {
    const undone = await undoDone(item.id);
    invalidate();
    const status = STATUS_LABELS[undone.status].toLowerCase();
    return undone.reopened
      ? `${item.title} is ${status} again.`
      : `${item.title} changed since; it is ${status}.`;
  };
  const update = useUpdateItem(
    useSaved("home", () => toast(`Marked done: ${item.title}.`, undo)),
  );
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
