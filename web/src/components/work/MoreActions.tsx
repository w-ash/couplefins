import { Ellipsis } from "lucide-react";
import { ResponsivePopover } from "@/components/ResponsivePopover";

export interface MoreAction {
  label: string;
  onSelect: () => void;
}

/** The actions a page keeps out of the way: a popover on a laptop, a sheet on a phone. */
export function MoreActions({
  label,
  actions,
}: {
  /** Names the menu, as "More for <item>". */
  label: string;
  actions: MoreAction[];
}) {
  return (
    <ResponsivePopover
      title={label}
      triggerLabel={label}
      triggerClassName="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-input bg-card px-3 text-sm font-medium text-secondary-foreground shadow-sm transition-colors hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      trigger={
        <>
          <Ellipsis className="size-4" aria-hidden />
          More
        </>
      }
      align="end"
      popoverClassName="min-w-56 overflow-hidden py-1"
    >
      {(close) => (
        <ul className="flex flex-col">
          {actions.map((action) => (
            <li key={action.label}>
              <button
                type="button"
                className="flex min-h-11 w-full items-center px-4 text-left text-sm text-foreground hover:bg-muted focus-visible:bg-muted focus-visible:outline-none"
                onClick={() => {
                  close();
                  action.onSelect();
                }}
              >
                {action.label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </ResponsivePopover>
  );
}
