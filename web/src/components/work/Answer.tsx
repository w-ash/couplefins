import { Check, X } from "lucide-react";
import { useUpdateItem } from "@/api/generated/work/work";
import { Button } from "@/components/Button";
import { FormError } from "@/components/form";
import { useInvalidate, useSaved } from "@/lib/query-keys";
import { UndoNotice } from "./UndoNotice";

/** A proposal answered: Yes opens it, No drops it. */
export interface Answered {
  id: string;
  title: string;
  yes: boolean;
}

const PROPOSED = { status: "proposed" } as const;

function answer(yes: boolean) {
  return yes ? ({ status: "open" } as const) : ({ status: "dropped" } as const);
}

/**
 * Yes and No on a Proposed item, each one tap with the default why. Yes opens it (an
 * unowned project or decision becomes the answerer's); No drops it.
 */
export function AnswerButtons({
  item,
  onAnswered,
}: {
  item: { id: string; title: string };
  onAnswered: (answered: Answered) => void;
}) {
  const invalidate = useInvalidate("work");
  const update = useUpdateItem({
    mutation: {
      onSuccess: (_, { data }) => {
        invalidate();
        onAnswered({ ...item, yes: data.changes.status === "open" });
      },
    },
  });
  const say = (yes: boolean) =>
    update.mutate({
      itemId: item.id,
      data: {
        changes: answer(yes),
        expect: PROPOSED,
        why: yes ? "Said yes on the Work page" : "Said no on the Work page",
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

/** The answer just given, with an Undo that makes the item Proposed again. */
export function AnsweredNotice({
  answered,
  onClose,
}: {
  answered: Answered;
  onClose: () => void;
}) {
  const update = useUpdateItem(useSaved("work"));
  const { title, yes } = answered;
  return (
    <UndoNotice
      message={
        update.isSuccess
          ? `${title} waits for an answer again.`
          : `${yes ? "Said yes to" : "Said no to"} ${title}.`
      }
      undo={
        update.isSuccess
          ? undefined
          : {
              run: () =>
                update.mutate({
                  itemId: answered.id,
                  data: {
                    changes: PROPOSED,
                    expect: answer(yes),
                    why: "Undid an answer on the Work page",
                  },
                }),
              pending: update.isPending,
              error: update.error,
              fallback: "Could not undo the answer",
            }
      }
      onClose={onClose}
    />
  );
}
