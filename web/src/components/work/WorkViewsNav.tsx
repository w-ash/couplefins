import { NavLink } from "react-router";
import { cn } from "@/lib/cn";

const WORK_VIEWS = [
  { path: "/work/map", label: "Map" },
  { path: "/work/timeline", label: "Timeline" },
  { path: "/work/areas", label: "Areas" },
  { path: "/work/places", label: "Places" },
] as const;

/** The four Work views as tabs: each is its own page, so a link opens the one it names. */
export function WorkViewsNav() {
  return (
    <nav aria-label="Work views" className="mb-4 sm:mb-6">
      <ul className="flex gap-1 rounded-lg bg-muted p-1">
        {WORK_VIEWS.map((view) => (
          <li key={view.path} className="flex-1">
            <NavLink
              to={view.path}
              className={({ isActive }) =>
                cn(
                  "flex min-h-11 items-center justify-center rounded-md px-2 text-center text-sm font-medium transition-colors duration-150",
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
