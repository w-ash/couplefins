import { Check, X } from "lucide-react";
import { updateItem, useUpdateItem } from "@/api/generated/home/home";
import { Button } from "@/components/Button";
import { FormError } from "@/components/form";
import { useUndoToast } from "@/components/UndoToast";
import { useInvalidate } from "@/lib/query-keys";

const PROPOSED = { status: "proposed" } as const;

function answer(yes: boolean) {
  return yes ? ({ status: "open" } as const) : ({ status: "dropped" } as const);
}

/**
 * Yes and No on a Proposed item, each one tap with the default why. Yes opens it (an
 * unowned project or decision becomes the answerer's); No drops it. A toast says which,
 * with an Undo that makes the item Proposed again.
 */
export function AnswerButtons({
  item,
}: {
  item: { id: string; title: string };
}) {
  const invalidate = useInvalidate("home");
  const toast = useUndoToast();
  const update = useUpdateItem({
    mutation: {
      onSuccess: (_, { data }) => {
        invalidate();
        const yes = data.changes.status === "open";
        toast(
          `${yes ? "Said yes to" : "Said no to"} ${item.title}.`,
          async () => {
            await updateItem(item.id, {
              changes: PROPOSED,
              expect: answer(yes),
              why: "Undid an answer on the Home page",
            });
            invalidate();
            return `${item.title} waits for an answer again.`;
          },
        );
      },
    },
  });
  const say = (yes: boolean) =>
    update.mutate({
      itemId: item.id,
      data: {
        changes: answer(yes),
        expect: PROPOSED,
        why: yes ? "Said yes on the Home page" : "Said no on the Home page",
      },
    });
  return (
    <div className="space-y-1">
      <div className="flex gap-2">
        <Button
          size="sm"
          variant="secondary"
          icon={<Check className="size-4" />}
          disabled={update.isPending}
          aria-label={`Yes: ${item.title}`}
          onClick={() => say(true)}
        >
          Yes
        </Button>
        <Button
          size="sm"
          variant="secondary"
          icon={<X className="size-4" />}
          disabled={update.isPending}
          aria-label={`No: ${item.title}`}
          onClick={() => say(false)}
        >
          No
        </Button>
      </div>
      <FormError error={update.error} fallback="Could not save the answer" />
    </div>
  );
}
