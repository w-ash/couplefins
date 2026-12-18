import { ChevronRight, ListChecks } from "lucide-react";
import { Link } from "react-router";
import { useGetHomeSummary } from "@/api/generated/home/home";
import { Card } from "@/components/Card";
import { ToneBadge } from "@/components/ToneBadge";
import { HOME_ROOT } from "@/lib/navigation";

/** Home on the Dashboard: how much needs you, and the line that leads it. */
export function HomeSummary() {
  const { data } = useGetHomeSummary();
  if (!data) return null;
  const { needs_you: count, lead } = data;
  return (
    <Card as="section" aria-label="Home" padding="none">
      <Link
        to={HOME_ROOT}
        className="block space-y-1 rounded-xl p-4 transition-colors duration-150 hover:bg-muted/40 focus-visible:outline-2 focus-visible:outline-ring"
      >
        <span className="flex items-center justify-between gap-3">
          <span className="flex items-center gap-2 font-medium text-foreground">
            <ListChecks className="size-4 text-icon-muted" aria-hidden />
            Home
          </span>
          <span className="flex items-center gap-1 text-sm text-muted-foreground">
            {count ? `Needs you · ${count}` : "Nothing needs you"}
            <ChevronRight className="size-4 text-icon-muted" aria-hidden />
          </span>
        </span>
        {lead && (
          <span className="flex items-start justify-between gap-3">
            <span className="min-w-0">
              <span className="block truncate text-sm text-foreground">
                {lead.title}
              </span>
              {lead.meta && (
                <span className="block truncate text-xs text-muted-foreground">
                  {lead.meta}
                </span>
              )}
            </span>
            {lead.late && <ToneBadge tone="destructive">Late</ToneBadge>}
          </span>
        )}
      </Link>
    </Card>
  );
}
