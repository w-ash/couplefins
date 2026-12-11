/** A status color family: coral for trouble, amber for a wait, teal for work to do. */
export type Tone = "destructive" | "warning" | "primary" | "muted";

export const TONE_BADGE_CLASSES: Record<Tone, string> = {
  destructive: "bg-destructive-muted text-destructive-muted-foreground",
  warning: "bg-warning-muted text-warning-muted-foreground",
  primary: "bg-primary-muted text-primary-muted-foreground",
  muted: "bg-muted text-muted-foreground",
};

const STATE_TONES: Record<string, Tone> = {
  late: "destructive",
  blocked: "warning",
  waiting: "warning",
  ready: "primary",
  underway: "primary",
  open: "primary",
  decided: "primary",
};

/** The tone of a Work item's computed state. */
export function stateTone(state: string): Tone {
  return STATE_TONES[state] ?? "muted";
}
