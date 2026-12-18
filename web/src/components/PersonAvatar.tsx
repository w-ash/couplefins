import { cn } from "@/lib/cn";
import { getPersonAccentColor } from "@/lib/persons";

type AvatarSize = "xs" | "sm" | "md" | "lg" | "xl";

/** Who an avatar stands for, as the server names it. */
export type AvatarTone =
  | "person_0"
  | "person_1"
  | "both"
  | "firm"
  | "place"
  | "agent";

const sizes: Record<AvatarSize, string> = {
  xs: "size-5.5 text-[10px] font-bold",
  sm: "size-7 text-xs font-semibold",
  md: "size-8 text-sm font-semibold",
  lg: "size-10 font-semibold",
  xl: "size-12 text-lg font-semibold",
};

/** Color and shape per tone: a firm and a place are square. */
const tones: Record<AvatarTone, string> = {
  person_0: "rounded-full bg-person-0-muted text-person-0-muted-foreground",
  person_1: "rounded-full bg-person-1-muted text-person-1-muted-foreground",
  both: "rounded-full bg-household-muted text-household-muted-foreground",
  firm: "rounded-md bg-muted text-muted-foreground",
  place: "rounded-md bg-muted text-muted-foreground",
  agent: "rounded-full bg-primary text-primary-foreground",
};

/**
 * A person's initial in a circle of their color, from their name and index; or the
 * server's initials and tone for anyone a Home record names.
 */
export function PersonAvatar(
  props: { size: AvatarSize } & (
    | {
        name: string;
        /** The person's creation-order index, which picks the color. */
        index: number;
      }
    | { avatar: { initials: string; tone: AvatarTone } }
  ),
) {
  const [text, look] =
    "avatar" in props
      ? [props.avatar.initials, tones[props.avatar.tone]]
      : [
          props.name.charAt(0).toUpperCase(),
          cn("rounded-full", getPersonAccentColor(props.index)),
        ];
  return (
    <span
      aria-hidden
      className={cn(
        "flex shrink-0 items-center justify-center",
        sizes[props.size],
        props.size === "xs" && text.length > 2 && "tracking-tighter",
        look,
      )}
    >
      {text}
    </span>
  );
}
