import { cn } from "@/lib/cn";
import { textLinkClass } from "@/lib/input-styles";

/** A text action on a list row, named for its item so a screen reader can tell them apart. */
export function RowAction({
  label,
  item,
  onClick,
}: {
  label: string;
  item: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={`${label}: ${item}`}
      className={cn(textLinkClass, "min-h-11 min-w-11 rounded-md px-2 text-sm")}
    >
      {label}
    </button>
  );
}
