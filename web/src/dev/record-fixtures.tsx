/**
 * What the record scenarios share: a fake API that answers the record, history and
 * pickers reads from builders, a query client seeded with them, and a stand-in for the
 * Home shell around the panel or page.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import {
  getGetHistoryQueryKey,
  getGetHomePickersQueryKey,
} from "@/api/generated/home/home";
import type { RecordResponse } from "@/api/generated/model";
import { RecordPanel } from "@/components/home/record/RecordPanel";
import { type RecordLink, recordKey } from "@/components/home/record/record";
import { UndoToastProvider } from "@/components/UndoToast";
import { cn } from "@/lib/cn";
import { historyRead, pickersRead } from "@/test/home/record-builders";
import { DEV_MARKER } from "./home-scenarios";

/** How the fake API answers a record read: with its record, never, or a failure. */
export type Answer = RecordResponse | "pending" | 404 | 500;

const answers = new Map<string, Answer>();
let installed = false;

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

/** Routes the page's `fetch` of `/api/v1/home/…` to `answers`; writes succeed. */
function installApi() {
  if (installed) return;
  installed = true;
  const real = window.fetch.bind(window);
  window.fetch = async (input, init) => {
    const url = new URL(String(input), window.location.origin);
    if (!url.pathname.startsWith("/api/v1/")) return real(input, init);
    const method = init?.method ?? "GET";
    if (method !== "GET") {
      if (url.pathname.endsWith("/undo-done"))
        return json(200, { status: "open", reopened: true });
      return json(200, "ok");
    }
    if (url.pathname.endsWith("/history")) return json(200, historyRead());
    if (url.pathname.endsWith("/home/pickers")) return json(200, pickersRead());
    const answer = answers.get(url.pathname);
    if (answer === "pending") return new Promise<Response>(() => {});
    if (answer === 404 || answer === undefined)
      return json(404, { error: { code: "NOT_FOUND", message: "Not found" } });
    if (answer === 500)
      return json(500, { error: { code: "SERVER", message: "Down" } });
    return json(200, answer);
  };
}

/** A query client that holds the scenario's records, as if read before. */
function seededClient(records: [RecordLink, Answer][]): QueryClient {
  installApi();
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false, staleTime: Number.POSITIVE_INFINITY },
    },
  });
  client.setQueryData(getGetHomePickersQueryKey(), pickersRead());
  for (const [link, answer] of records) {
    const [path] = recordKey(link);
    answers.set(path, answer);
    if (typeof answer === "object") {
      client.setQueryData(recordKey(link), answer);
      client.setQueryData(getGetHistoryQueryKey(link.id), historyRead());
    }
  }
  return client;
}

/**
 * The scenario's frame: its records seeded, and a stand-in shell (the sidebar, folded
 * to its rail while a panel is open under 1600 px, and the main column with the toast).
 */
export function Fixture({
  records,
  panel = false,
  children,
}: {
  records: [RecordLink, Answer][];
  panel?: boolean;
  children: ReactNode;
}) {
  const [client] = useState(() => seededClient(records));
  return (
    <QueryClientProvider client={client}>
      <div
        data-gallery={DEV_MARKER}
        className="flex h-screen overflow-hidden bg-background text-foreground"
      >
        <div
          aria-hidden
          className={cn(
            "hidden shrink-0 border-r border-border bg-card md:block",
            panel ? "w-15 min-[1600px]:w-56" : "w-56",
          )}
        />
        <div className="relative flex min-w-0 flex-1">
          <UndoToastProvider>{children}</UndoToastProvider>
        </div>
      </div>
    </QueryClientProvider>
  );
}

/** A stand-in for the list or table the record opened from; another worker builds it. */
export function Placeholder({
  label,
  className,
}: {
  label: string;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex min-h-40 items-center justify-center rounded-lg border border-dashed border-border text-sm text-muted-foreground",
        className,
      )}
    >
      {label}
    </div>
  );
}

/** A list page's pane with nothing in it but its title. */
export function Pane({ title }: { title: string }) {
  return (
    <main className="hidden min-w-0 flex-1 flex-col md:flex">
      <h1 className="px-6 pt-3.5 pb-2.5 text-2xl font-semibold">{title}</h1>
      <div className="px-6">
        <Placeholder label="List (HomeTable)" className="min-h-96" />
      </div>
    </main>
  );
}

/**
 * The panel as the shell mounts it: its record and depth in the history entry, a
 * related link pushing one, Back popping it.
 */
export function PanelHost({ start }: { start: RecordLink }) {
  const location = useLocation();
  const navigate = useNavigate();
  const state = location.state as { link?: RecordLink; depth?: number } | null;
  const link = state?.link ?? start;
  const depth = state?.depth ?? 0;
  return (
    <RecordPanel
      link={link}
      depth={depth}
      onClose={() => {}}
      onOpen={(next, backTitle) =>
        navigate(`${location.pathname}${location.search}`, {
          state: { link: next, depth: depth + 1, backTitle },
        })
      }
    />
  );
}
