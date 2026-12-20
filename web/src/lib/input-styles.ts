/** An input's border, surface, text, and focus ring; the caller sets its padding. */
export const inputSurfaceClass =
  "rounded-lg border border-input bg-card text-sm text-foreground shadow-sm placeholder:text-placeholder disabled:cursor-not-allowed disabled:opacity-50 focus:border-ring focus:ring-1 focus:ring-ring focus:outline-none";

const inputCoreClass = `${inputSurfaceClass} px-3`;

export const baseInputClass = `${inputCoreClass} min-h-11 py-2`;

export const selectInputClass = `${inputCoreClass} min-h-11 py-1.5`;

export const percentInputClass = `w-20 tabular-nums ${baseInputClass}`;

export const triggerButtonClass =
  "inline-flex items-center gap-2 rounded-lg border border-input bg-card px-3 py-1.5 text-sm font-medium text-foreground shadow-sm transition-colors hover:bg-muted";

export const actionLinkClass =
  "inline-flex items-center gap-2 rounded-lg border border-border bg-card px-4 py-2.5 text-sm font-medium text-foreground shadow-sm transition-colors duration-150 hover:bg-muted";

export const inputErrorClass =
  "border-negative focus:border-negative focus:ring-negative";

export const textLinkClass = "font-medium text-primary hover:underline";

/** Controls in a box that clips, or that fill their row, draw their focus ring inside. */
export const INSET_FOCUS = "focus-visible:outline-offset-[-2px]";

/** A link in Home's tables, panel and pages: body text over a quiet underline that darkens on hover. */
export const homeLinkClass =
  "rounded-xs text-foreground underline decoration-muted-foreground/80 underline-offset-2 hover:decoration-current focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring";
