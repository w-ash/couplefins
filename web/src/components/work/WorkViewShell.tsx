import { ArrowLeft } from "lucide-react";
import type { ReactNode } from "react";
import { Link, NavLink } from "react-router";
import { PageHeader } from "@/components/PageHeader";
import { PageError, PageLoading } from "@/components/PageStates";
import { cn } from "@/lib/cn";
import { PAGE_PADDING } from "@/lib/layout";

export const WORK_VIEWS = [
  { path: "/work/map", label: "Map" },
  { path: "/work/timeline", label: "Timeline" },
  { path: "/work/areas", label: "Areas" },
  { path: "/work/places", label: "Places" },
] as const;

/** The four Work views as tabs: each is its own page, so a link opens the one it names. */
function WorkViewsNav() {
  return (
    <nav aria-label="Work views" className="mb-4 sm:mb-6">
      <ul className="flex gap-1 rounded-lg bg-muted p-1">
        {WORK_VIEWS.map((view) => (
          <li key={view.path} className="flex-1">
            <NavLink
              to={view.path}
              className={({ isActive }) =>
                cn(
                  "block rounded-md px-2 py-1.5 text-center text-sm font-medium transition-colors duration-150",
                  isActive
                    ? "bg-card text-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground",
                )
              }
            >
              {view.label}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}

/** A Work view's page: back to Work, the title, the tabs, then loading, error, or the view. */
export function WorkViewShell({
  icon,
  title,
  isLoading,
  ready,
  error,
  onRetry,
  children,
}: {
  icon: ReactNode;
  title: string;
  isLoading: boolean;
  ready: boolean;
  error: unknown;
  onRetry: () => void;
  children: ReactNode;
}) {
  return (
    <div className={cn("mx-auto max-w-5xl", PAGE_PADDING)}>
      <Link
        to="/work"
        className="mb-3 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="size-4" />
        Work
      </Link>
      <PageHeader icon={icon} title={title} />
      <WorkViewsNav />
      {isLoading && <PageLoading label="Loading the work..." />}
      {!isLoading && !ready && <PageError error={error} onRetry={onRetry} />}
      {ready && children}
    </div>
  );
}
