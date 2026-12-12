import { cn } from "@/lib/cn";

/** Elevated hero card — settlement status, key figures. */
export const heroCardClass =
  "rounded-xl border border-primary/20 bg-card shadow-md";

/** tr inside thead — bottom border + muted left-aligned text for column labels. */
export const tableHeaderRowClass =
  "border-b border-border text-left text-muted-foreground";

/** th/td in a compact table: every column after the first gets a left gutter. */
export const cellClass = "py-2 pl-4 first:pl-0";

/** th/td of a right-aligned money column. */
export const amountCellClass = cn(cellClass, "text-right tabular-nums");

/** th of a compact table. */
export const headerCellClass = cn(cellClass, "font-medium");

/** th of a right-aligned money column. */
export const amountHeaderCellClass = cn(amountCellClass, "font-medium");

/** th/td of a column a phone leaves out, so the amounts keep their room. */
export const wideOnlyClass = "hidden sm:table-cell";

/** A line under a row's first cell that gives a phone the wide-only columns' figures. */
export const phoneNoteClass = "mt-0.5 text-xs text-muted-foreground sm:hidden";

/** A card inside a top-level card. */
export const nestedCardClass = "rounded-lg border border-border p-4";
