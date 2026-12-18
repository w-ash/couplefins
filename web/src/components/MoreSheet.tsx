import { Link } from "react-router";
import { useCurrentNav } from "@/hooks/useCurrentNav";
import { useFeatures } from "@/hooks/useFeatures";
import { cn } from "@/lib/cn";
import { CHAT_ROUTE, type NavRoute } from "@/lib/navigation";
import { BottomSheet } from "./BottomSheet";
import { LoggedInUser } from "./LoggedInUser";

/** The phone's More sheet: `routes`, then Ask when chat is on, then who is signed in. */
export function MoreSheet({
  open,
  onClose,
  routes,
}: {
  open: boolean;
  onClose: () => void;
  routes: NavRoute[];
}) {
  const { chat } = useFeatures();
  const { active } = useCurrentNav();
  const links = chat ? [...routes, CHAT_ROUTE] : routes;
  return (
    <BottomSheet open={open} onClose={onClose}>
      <div className="space-y-0.5">
        {links.map(({ to, label, icon: Icon }) => (
          <Link
            key={to}
            to={to}
            onClick={onClose}
            aria-current={to === active ? "page" : undefined}
            className={cn(
              "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors",
              to === active
                ? "bg-accent font-medium text-accent-foreground"
                : "text-foreground hover:bg-muted",
            )}
          >
            <Icon className="size-[18px]" />
            {label}
          </Link>
        ))}
      </div>

      <div className="mt-3 border-t border-border px-1 pt-3">
        <LoggedInUser />
      </div>
    </BottomSheet>
  );
}
