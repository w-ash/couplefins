import { ArrowLeft } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import {
  InlineLoading,
  PageEmpty,
  PageError,
  PageLoading,
} from "@/components/PageStates";
import { cn } from "@/lib/cn";

const WIDTHS = {
  "3xl": "max-w-3xl",
  "4xl": "max-w-4xl",
  "5xl": "max-w-5xl",
} as const;

/**
 * A page: an optional link back, the title row with its actions, an optional
 * nav, then the content. The title row shows once `title` is known.
 */
export function Page({
  width,
  icon,
  title,
  badge,
  back,
  actions,
  nav,
  children,
}: {
  width: keyof typeof WIDTHS;
  icon: ReactNode;
  title: string | undefined;
  badge?: ReactNode;
  back?: { to: string; label: string };
  actions?: ReactNode;
  nav?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className={cn("mx-auto px-4 py-6 md:px-6 md:py-12", WIDTHS[width])}>
      {back && (
        <Link
          to={back.to}
          className="mb-3 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="size-4" />
          {back.label}
        </Link>
      )}
      {title !== undefined && (
        <div className="mb-6 flex flex-col gap-3 sm:mb-8 sm:flex-row sm:items-center sm:justify-between">
          <h1 className="flex items-center gap-2.5 font-semibold text-2xl text-foreground">
            {icon}
            {title}
            {badge}
          </h1>
          {actions}
        </div>
      )}
      {nav}
      {children}
    </div>
  );
}

/** The parts of a query result that Loaded reads. */
export interface QueryState<T> {
  data: T | undefined;
  isLoading: boolean;
  error: unknown;
  refetch: () => unknown;
}

type Data<Q extends QueryState<unknown>> = Exclude<Q["data"], undefined>;

/** Two queries as one, loaded when both are. */
export function bothQueries<
  QA extends QueryState<unknown>,
  QB extends QueryState<unknown>,
>(a: QA, b: QB): QueryState<[Data<QA>, Data<QB>]> {
  return {
    data:
      a.data !== undefined && b.data !== undefined
        ? [a.data as Data<QA>, b.data as Data<QB>]
        : undefined,
    isLoading: a.isLoading || b.isLoading,
    error: a.error ?? b.error,
    refetch: () => {
      void a.refetch();
      void b.refetch();
    },
  };
}

/**
 * Renders its children with the query's data. Before then it shows the loading
 * line; with no data after loading, it shows `notFound` when the query did not
 * fail, and the error otherwise. Cached data stays on screen through a failed
 * refetch.
 */
export function Loaded<Q extends QueryState<unknown>>({
  query,
  label,
  inline = false,
  errorFallback,
  notFound,
  children,
}: {
  query: Q;
  label: string;
  /** A one-line loading state, for a list inside a card. */
  inline?: boolean;
  errorFallback?: string;
  notFound?: { icon: ReactNode; heading: string; description: string };
  children: (data: Data<Q>) => ReactNode;
}) {
  if (query.isLoading) {
    return inline ? (
      <InlineLoading label={label} />
    ) : (
      <PageLoading label={label} />
    );
  }
  if (query.data === undefined) {
    if (notFound && !query.error) return <PageEmpty {...notFound} />;
    return (
      <PageError
        error={query.error}
        onRetry={() => void query.refetch()}
        fallback={errorFallback}
      />
    );
  }
  return children(query.data as Data<Q>);
}
