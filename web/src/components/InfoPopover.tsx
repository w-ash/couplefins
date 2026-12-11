import { Info } from "lucide-react";
import type { ReactNode } from "react";
import { ResponsivePopover } from "@/components/ResponsivePopover";

export function InfoPopover({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <ResponsivePopover
      title={label}
      triggerLabel={label}
      trigger={
        <Info
          aria-hidden="true"
          className="size-3.5 text-muted-foreground hover:text-foreground"
        />
      }
      align="end"
      popoverClassName="w-72 max-w-[calc(100vw-2rem)] p-3 text-xs leading-relaxed text-popover-foreground"
    >
      {() => <div className="space-y-1.5">{children}</div>}
    </ResponsivePopover>
  );
}
