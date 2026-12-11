import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Pill } from "@/components/Pill";

/**
 * A section's title, with an optional description and meta line under it and
 * actions at its right. The actions wrap below it, and among themselves, when the row is narrow.
 */
export function SectionHeader({
  title,
  description,
  meta,
  action,
  icon: Icon,
  id,
  example = false,
}: {
  title: string;
  description?: string;
  meta?: ReactNode;
  action?: ReactNode;
  icon?: LucideIcon;
  id?: string;
  /** Marks the section as showing example figures. */
  example?: boolean;
}) {
  return (
    <div className="mb-3 flex flex-wrap items-start justify-between gap-x-3 gap-y-2">
      <div className="min-w-0">
        <div className="flex items-center gap-2">
          <h2
            id={id}
            className="flex items-center gap-2 font-medium text-lg text-foreground"
          >
            {Icon && <Icon className="size-5" aria-hidden />}
            {title}
          </h2>
          {example && (
            <Pill title="Example figures — not yet from the real ledger">
              Example
            </Pill>
          )}
        </div>
        {description && (
          <p className="mt-1 text-xs text-muted-foreground">{description}</p>
        )}
        {meta && (
          <div className="mt-1 text-xs text-muted-foreground">{meta}</div>
        )}
      </div>
      {action && (
        <div className="ml-auto flex min-w-0 max-w-full flex-wrap justify-end gap-2">
          {action}
        </div>
      )}
    </div>
  );
}
