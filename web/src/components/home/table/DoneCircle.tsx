import { Check } from "lucide-react";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";

/** The circle and its check, per size in px. */
const LOOK = {
  18: { circle: "size-4.5", check: "size-3" },
  24: { circle: "size-6", check: "size-4" },
} as const;

/** The box around the circle: a slot just larger than it, or a 44 px touch target. */
const HIT = {
  slot: { 18: "size-6", 24: "size-7" },
  touch: { 18: "size-11", 24: "size-11" },
} as const;

/** The write of a done mark, as the read sends it: its words and how to run it. */
interface DoneToggle {
  label: string;
  run: () => void;
}

/**
 * A task's done mark. With `toggle` it is a button named "{label}: {title}" from the
 * toggle's words. Without it the circle is the mark alone, dashed and hidden from
 * assistive tech, for a task the reader cannot complete.
 */
export function DoneCircle({
  size,
  hit = "slot",
  done,
  title,
  toggle,
  pending = false,
}: {
  size: 18 | 24;
  hit?: "slot" | "touch";
  done: boolean;
  title: string;
  toggle?: DoneToggle;
  /** A toggle is saving: the circle fades at its size until the new state lands. */
  pending?: boolean;
}) {
  const look = LOOK[size];
  const circle = cn(
    "flex shrink-0 items-center justify-center rounded-full",
    look.circle,
    done ? "border-primary bg-primary" : "border-muted-foreground",
  );
  const box = cn(
    "inline-flex shrink-0 items-center justify-center rounded-full",
    HIT[hit][size],
  );
  if (!toggle) {
    return (
      <span aria-hidden className={box}>
        {/* A dashed border under 2 px draws as 1 px. */}
        <span className={cn(circle, "border-2 border-dashed")} />
      </span>
    );
  }
  return (
    <button
      type="button"
      aria-label={W["row.action_name"](toggle.label, title)}
      aria-busy={pending || undefined}
      onClick={toggle.run}
      className={cn("group", box, pending && "cursor-progress")}
    >
      <span
        className={cn(
          circle,
          "border-[1.5px] transition-colors",
          pending && "opacity-50",
          done
            ? "group-hover:border-primary-hover group-hover:bg-primary-hover"
            : "group-hover:border-primary",
        )}
      >
        <Check
          aria-hidden
          className={cn(
            look.check,
            "[stroke-width:3]",
            done
              ? "text-primary-foreground"
              : "text-primary opacity-0 group-hover:opacity-100",
          )}
        />
      </span>
    </button>
  );
}
