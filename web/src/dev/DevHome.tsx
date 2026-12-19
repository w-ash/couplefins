import {
  type ComponentType,
  lazy,
  Suspense,
  useLayoutEffect,
  useMemo,
  useState,
} from "react";
import { createBrowserRouter, RouterProvider } from "react-router";
import { homeLinkClass } from "@/lib/input-styles";
import { DEV_MARKER, SCENARIOS } from "./home-scenarios";

/** The page's `?name=` value. */
const param = (name: string) =>
  new URLSearchParams(window.location.search).get(name);

/** One scenario, drawn in the scheme `?theme=` names. */
function ScenarioView({ name }: { name: string }) {
  const theme = param("theme");
  // Runs after ThemeProvider applied the stored theme, since this module loads lazily.
  useLayoutEffect(() => {
    if (theme === "light" || theme === "dark") {
      document.documentElement.classList.toggle("dark", theme === "dark");
    }
  }, [theme]);
  const scenario = SCENARIOS[name];
  const Scenario = useMemo<ComponentType>(
    () => lazy(() => scenario.load().then((c) => ({ default: c }))),
    [scenario],
  );
  return (
    <Suspense fallback={null}>
      <div data-gallery={DEV_MARKER} data-scenario-ready={name}>
        <Scenario />
      </div>
    </Suspense>
  );
}

/** The scenario `?scenario=` names; with none, or an unknown one, the list of them all. */
function Gallery() {
  const name = param("scenario");
  if (name && SCENARIOS[name]) return <ScenarioView name={name} />;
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

/**
 * The dev-only fixture route: no API, no sign-in. A scenario of the real shell brings
 * its own router; every other draws under this route's.
 */
export function DevHome() {
  const name = param("scenario");
  const [router] = useState(() =>
    name && SCENARIOS[name]?.shell
      ? null
      : createBrowserRouter([{ path: "/dev/home", element: <Gallery /> }]),
  );
  return router ? (
    <RouterProvider router={router} />
  ) : (
    <ScenarioView name={name ?? ""} />
  );
}
