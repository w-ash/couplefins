import { Link } from "react-router";
import { useCurrentNav } from "@/hooks/useCurrentNav";
import { cn } from "@/lib/cn";
import { TIERS } from "@/lib/navigation";

/** The Money | Home switch. Each half opens its tier's first page. */
export function TierSwitch() {
  const current = useCurrentNav().tier;
  return (
    <nav aria-label="Tiers">
      <ul className="grid grid-cols-2 gap-1 rounded-lg bg-muted p-1">
        {TIERS.map((tier) => {
          const isCurrent = tier === current;
          return (
            <li key={tier.label}>
              <Link
                to={tier.routes[0].to}
                aria-current={isCurrent ? "true" : undefined}
                className={cn(
                  "flex min-h-11 md:min-h-9 items-center justify-center rounded-md px-2 text-sm font-medium transition-colors duration-150",
                  isCurrent
                    ? "bg-card text-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                {tier.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
