/**
 * What the scenarios share: steps run once on mount, and for the record scenarios the
 * fake API, a query client seeded with their records, and a stand-in for the Home
 * shell around the panel or page.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { type ReactNode, useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import {
  getGetHistoryQueryKey,
  getGetHomePickersQueryKey,
} from "@/api/generated/home/home";
import { RecordPanel } from "@/components/home/record/RecordPanel";
import { type RecordLink, recordKey } from "@/components/home/record/record";
import { RecordWriteProvider } from "@/components/home/record/useRecordWrite";
import { UndoToastProvider } from "@/components/UndoToast";
import { cn } from "@/lib/cn";
import { historyRead, pickersRead } from "@/test/home/record-builders";
import { type Answer, answers, installApi } from "./home-api";
import { DEV_MARKER } from "./home-scenarios";

/** Waits `n` frames. */
export const frames = (n: number) =>
  new Promise<void>((done) => {
    const next = (left: number) =>
      left === 0 ? done() : requestAnimationFrame(() => next(left - 1));
    next(n);
  });

/** The button whose words are `name`, if one shows. */
export const buttonNamed = (name: string) =>
  [...document.querySelectorAll("button")].find(
    (b) => b.textContent?.trim() === name,
  );

/**
 * Runs `act` once, after the scenario's first frame. Until it and the frames after it
 * are done the scenario shows a pending mark, which the fixture spec waits out; if it
 * throws, the scenario shows an error mark, which fails the spec.
 */
export function useOnMount(act: () => unknown) {
  const [pending, setPending] = useState(true);
  const [failed, setFailed] = useState<string | null>(null);
  // biome-ignore lint/correctness/useExhaustiveDependencies: once, on mount.
  useEffect(() => {
    // StrictMode mounts twice; only the run that is not cleaned up acts.
    let cancelled = false;
    void (async () => {
      await frames(2);
      if (cancelled) return;
      try {
        await act();
        await frames(3);
      } catch (error) {
        setFailed(String(error));
      } finally {
        setPending(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);
  if (failed) return <p data-scenario-error>{failed}</p>;
  return pending && <span data-scenario-pending hidden />;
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
          <UndoToastProvider>
            <RecordWriteProvider>{children}</RecordWriteProvider>
          </UndoToastProvider>
        </div>
      </div>
    </QueryClientProvider>
  );
}

/** A list page's pane with nothing in it but its title. */
export function Pane({ title }: { title: string }) {
  return (
    <main className="hidden min-w-0 flex-1 flex-col md:flex">
      <h1 className="px-6 pt-3.5 pb-2.5 text-2xl font-semibold">{title}</h1>
      <div className="px-6">
        <div className="flex min-h-40 items-center justify-center rounded-lg border border-dashed border-border text-sm text-muted-foreground min-h-96">
          List (HomeTable)
        </div>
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
  const state = location.state as {
    link?: RecordLink;
    depth?: number;
    backTitle?: string;
  } | null;
  const link = state?.link ?? start;
  const depth = state?.depth ?? 0;
  return (
    <RecordPanel
      link={link}
      depth={depth}
      backTitle={state?.backTitle}
      onClose={() => {}}
      onOpen={(next, backTitle) =>
        navigate(`${location.pathname}${location.search}`, {
          state: { link: next, depth: depth + 1, backTitle },
        })
      }
    />
  );
}
