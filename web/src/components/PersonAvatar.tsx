import { cn } from "@/lib/cn";
import { getPersonAccentColor } from "@/lib/persons";

type AvatarSize = "sm" | "md" | "lg";

const sizes: Record<AvatarSize, string> = {
  sm: "size-7 text-xs",
  md: "size-10",
  lg: "size-12 text-lg",
};

/** A person's initial in a circle of their color. */
export function PersonAvatar({
  name,
  index,
  size,
}: {
  name: string;
  /** The person's creation-order index, which picks the color. */
  index: number;
  size: AvatarSize;
}) {
  return (
    <span
      aria-hidden
      className={cn(
        "flex shrink-0 items-center justify-center rounded-full font-semibold",
        sizes[size],
        getPersonAccentColor(index),
      )}
    >
      {name.charAt(0).toUpperCase()}
    </span>
  );
}
