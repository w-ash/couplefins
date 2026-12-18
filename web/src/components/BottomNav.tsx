import { MoreHorizontal } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { useCurrentNav } from "@/hooks/useCurrentNav";
import { cn } from "@/lib/cn";
import { SETTINGS_ROUTE } from "@/lib/navigation";
import { MoreSheet } from "./MoreSheet";

/** The phone's tabs: the current tier's first four pages, then More for the rest. */
const TABS = 4;

const tabClass =
  "flex flex-1 flex-col items-center gap-0.5 border-t-2 pb-1.5 pt-2 text-[10px] transition-colors";

export function BottomNav() {
  const [moreOpen, setMoreOpen] = useState(false);
  const { tier, active } = useCurrentNav();

  return (
    <>
      <nav
        aria-label="Mobile navigation"
        className="fixed bottom-0 left-0 right-0 z-50 border-t border-border bg-card pb-[env(safe-area-inset-bottom)] md:hidden"
      >
        <div className="flex items-stretch">
          {tier.routes
            .slice(0, TABS)
            .map(({ to, label, shortLabel, icon: Icon }) => (
              <Link
                key={to}
                to={to}
                aria-current={to === active ? "page" : undefined}
                className={cn(
                  tabClass,
                  to === active
                    ? "border-primary font-medium text-primary"
                    : "border-transparent text-muted-foreground",
                )}
              >
                <Icon className="size-5" />
                {shortLabel ?? label}
              </Link>
            ))}
          <button
            type="button"
            onClick={() => setMoreOpen(true)}
            className={cn(tabClass, "border-transparent text-muted-foreground")}
          >
            <MoreHorizontal className="size-5" />
            More
          </button>
        </div>
      </nav>

      <MoreSheet
        open={moreOpen}
        onClose={() => setMoreOpen(false)}
        routes={[...tier.routes.slice(TABS), SETTINGS_ROUTE]}
      />
    </>
  );
}
