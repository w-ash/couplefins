import {
  type ComponentType,
  lazy,
  Suspense,
  useLayoutEffect,
  useMemo,
} from "react";
import {
  createBrowserRouter,
  RouterProvider,
  useSearchParams,
} from "react-router";
import { homeLinkClass } from "@/lib/input-styles";
import { DEV_MARKER, SCENARIOS } from "./home-scenarios";

/**
 * One scenario from `?scenario=`, drawn in the scheme `?theme=` names; with no
 * scenario, the list of them all.
 */
function Gallery() {
  const [params] = useSearchParams();
  const name = params.get("scenario");
  const theme = params.get("theme");

  // Runs after ThemeProvider applied the stored theme, since this module loads lazily.
  useLayoutEffect(() => {
    if (theme === "light" || theme === "dark") {
      document.documentElement.classList.toggle("dark", theme === "dark");
    }
  }, [theme]);

  const scenario = name ? SCENARIOS[name] : undefined;
  const Scenario = useMemo<ComponentType | null>(
    () =>
      scenario
        ? lazy(() => scenario.load().then((c) => ({ default: c })))
        : null,
    [scenario],
  );

  if (!Scenario) {
    return (
      <main
        data-gallery={DEV_MARKER}
        className="min-h-screen bg-background p-8 text-foreground"
      >
        <h1 className="text-2xl font-semibold">
          {name ? `No scenario named "${name}"` : "Fixture scenarios"}
        </h1>
        <ul className="mt-4 space-y-1 text-sm">
          {Object.keys(SCENARIOS).map((key) => (
            <li key={key}>
              <a className={homeLinkClass} href={`?scenario=${key}`}>
                {key}
              </a>
            </li>
          ))}
        </ul>
      </main>
    );
  }
  return (
    <Suspense fallback={null}>
      <div data-gallery={DEV_MARKER} data-scenario-ready={name}>
        <Scenario />
      </div>
    </Suspense>
  );
}

const router = createBrowserRouter([
  { path: "/dev/home", element: <Gallery /> },
]);

/** The dev-only fixture route: no API, no sign-in. */
export function DevHome() {
  return <RouterProvider router={router} />;
}
