import { RefreshCw } from "lucide-react";
import { type ComponentType, lazy, useEffect } from "react";
import { createBrowserRouter, Navigate, RouterProvider } from "react-router";
import { AuthShell } from "@/components/AuthShell";
import { PageError, Spinner } from "@/components/PageStates";
import { ApiError, setOnUnauthorized } from "./api/client";
import { useGetMe, useListAuthPersons } from "./api/generated/auth/auth";
import { useHealthCheck } from "./api/generated/health/health";
import { Button } from "./components/Button";
import { useTheme } from "./components/ThemeProvider";
import { AppLayout } from "./layouts/AppLayout";
import { useIdentityStore } from "./lib/identity";
import { isValidTheme } from "./lib/theme";
import { AccountPage } from "./pages/AccountPage";
import { BudgetPage } from "./pages/BudgetPage";
import { DashboardPage } from "./pages/DashboardPage";
import { LoginPage } from "./pages/LoginPage";
import { SetInitialPasswordPage } from "./pages/SetInitialPasswordPage";
import { SettingsPage } from "./pages/SettingsPage";
import { SettleUpPage } from "./pages/SettleUpPage";
import { SetupPage } from "./pages/SetupPage";
import { UploadPage } from "./pages/UploadPage";

/** A page loaded on first visit: `name` is its export from the module. */
function lazyPage<K extends string>(
  load: () => Promise<Record<K, ComponentType>>,
  name: K,
): ComponentType {
  return lazy<ComponentType>(() => load().then((m) => ({ default: m[name] })));
}

const PAGES: [string, ComponentType][] = [
  [
    "transactions",
    lazyPage(() => import("./pages/TransactionsPage"), "TransactionsPage"),
  ],
  ["settle", SettleUpPage],
  ["budget", BudgetPage],
  ["insights", lazyPage(() => import("./pages/InsightsPage"), "InsightsPage")],
  ["house", lazyPage(() => import("./pages/HousePage"), "HousePage")],
  ["work", lazyPage(() => import("./pages/WorkPage"), "WorkPage")],
  [
    "work/projects/:id",
    lazyPage(() => import("./pages/WorkProjectPage"), "WorkProjectPage"),
  ],
  [
    "work/decisions/:id",
    lazyPage(() => import("./pages/WorkDecisionPage"), "WorkDecisionPage"),
  ],
  [
    "work/review",
    lazyPage(() => import("./pages/WorkReviewPage"), "WorkReviewPage"),
  ],
  [
    "work/records",
    lazyPage(() => import("./pages/WorkRecordsPage"), "WorkRecordsPage"),
  ],
  ["work/map", lazyPage(() => import("./pages/WorkMapPage"), "WorkMapPage")],
  [
    "work/timeline",
    lazyPage(() => import("./pages/WorkTimelinePage"), "WorkTimelinePage"),
  ],
  [
    "work/areas",
    lazyPage(() => import("./pages/WorkAreasPage"), "WorkAreasPage"),
  ],
  [
    "work/places",
    lazyPage(() => import("./pages/WorkPlacesPage"), "WorkPlacesPage"),
  ],
  ["upload", UploadPage],
  ["settings", SettingsPage],
  ["account", AccountPage],
  ["ask", lazyPage(() => import("./pages/AskPage"), "AskPage")],
];

const router = createBrowserRouter([
  {
    element: <AppLayout />,
    children: [
      { index: true, element: <DashboardPage /> },
      ...PAGES.map(([path, Page]) => ({ path, element: <Page /> })),
      { path: "*", element: <Navigate to="/" replace /> },
    ],
  },
]);

function is401(error: unknown): boolean {
  return error instanceof ApiError && error.status === 401;
}

function LoadingScreen() {
  return (
    <output
      aria-label="Loading CoupleFins"
      className="flex min-h-screen items-center justify-center bg-background"
    >
      <Spinner />
      <span className="sr-only">Loading...</span>
    </output>
  );
}

function ErrorScreen({
  error,
  onRetry,
}: {
  error: unknown;
  onRetry: () => void;
}) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-background px-6">
      <PageError
        error={error}
        onRetry={onRetry}
        fallback="Could not connect to the server"
      />
    </div>
  );
}

function UpgradeScreen({
  schemaVersion,
  schemaCurrent,
  onRetry,
}: {
  schemaVersion: string;
  schemaCurrent: string;
  onRetry: () => void;
}) {
  const codeBehind = schemaCurrent > schemaVersion;
  return (
    <AuthShell
      warning
      title="Update Required"
      subtitle={
        codeBehind
          ? "Couplefins has been updated. Pull the latest code and restart your dev server."
          : "The database needs migration. Restart your dev server to apply it."
      }
    >
      <div className="rounded-lg border border-border bg-surface p-4">
        <p className="mb-3 text-xs font-medium text-muted-foreground">
          Run in your terminal:
        </p>
        <pre className="rounded-md bg-background p-3 font-mono text-sm text-foreground">
          {codeBehind ? "git pull origin main && make dev" : "make dev"}
        </pre>
      </div>
      <p className="mt-4 text-center text-xs text-muted-foreground">
        Expected schema {schemaVersion}, database has {schemaCurrent}
      </p>
      <div className="mt-6 text-center">
        <Button
          variant="secondary"
          size="sm"
          onClick={onRetry}
          icon={<RefreshCw className="size-3.5" />}
        >
          Check Again
        </Button>
      </div>
    </AuthShell>
  );
}

export function App() {
  const currentPersonId = useIdentityStore((s) => s.currentPersonId);
  const { setTheme, resetToSystem } = useTheme();

  const healthQuery = useHealthCheck({ query: { retry: false } });
  const health = healthQuery.data;
  const schemaOk = health?.schema_ok ?? false;

  const meQuery = useGetMe({ query: { retry: false, enabled: schemaOk } });

  const authPersonsQuery = useListAuthPersons({
    query: { enabled: schemaOk && meQuery.isError && is401(meQuery.error) },
  });

  // Populate identity + theme from /auth/me response
  useEffect(() => {
    if (meQuery.data) {
      const person = meQuery.data;
      useIdentityStore.getState().setFromAuthResponse(person);
      const pref = person.theme_preference;
      if (isValidTheme(pref)) {
        setTheme(pref);
      }
    }
  }, [meQuery.data, setTheme]);

  // A 401 while signed in ends the session. A 401 before then is a refused
  // sign-in, which the form shows.
  useEffect(() => {
    setOnUnauthorized(() => {
      if (!useIdentityStore.getState().currentPersonId) return;
      useIdentityStore.getState().clearIdentity();
      resetToSystem();
      meQuery.refetch();
    });
  }, [meQuery.refetch, resetToSystem]);

  if (healthQuery.isLoading) return <LoadingScreen />;

  if (healthQuery.isError) {
    return (
      <ErrorScreen
        error={healthQuery.error}
        onRetry={() => healthQuery.refetch()}
      />
    );
  }

  if (health && !schemaOk) {
    return (
      <UpgradeScreen
        schemaVersion={health.schema_version}
        schemaCurrent={health.schema_current}
        onRetry={() => healthQuery.refetch()}
      />
    );
  }

  if (meQuery.isLoading) return <LoadingScreen />;

  if (meQuery.isSuccess && currentPersonId) {
    return <RouterProvider router={router} />;
  }

  if (meQuery.isError && is401(meQuery.error)) {
    if (authPersonsQuery.isLoading) return <LoadingScreen />;

    const persons = authPersonsQuery.data ?? [];

    if (persons.length < 2) {
      return <SetupPage />;
    }

    if (persons.some((p) => !p.has_password)) {
      return (
        <SetInitialPasswordPage
          persons={persons}
          onSuccess={() => meQuery.refetch()}
        />
      );
    }

    return <LoginPage persons={persons} onSuccess={() => meQuery.refetch()} />;
  }

  if (meQuery.isError) {
    return (
      <ErrorScreen error={meQuery.error} onRetry={() => meQuery.refetch()} />
    );
  }

  return <LoadingScreen />;
}
