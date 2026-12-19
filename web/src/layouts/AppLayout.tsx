import { lazy, Suspense, useCallback } from "react";
import { Outlet, useLocation } from "react-router";
import { useHealthCheck } from "@/api/generated/health/health";
import { BottomNav } from "@/components/BottomNav";
import { ChatEdgeTab } from "@/components/chat/ChatEdgeTab";
import { Spinner } from "@/components/PageStates";
import { Sidebar } from "@/components/Sidebar";
import { TierSwitch } from "@/components/TierSwitch";
import { TokenExpiryBanner } from "@/components/TokenExpiryBanner";
import { UndoToastProvider } from "@/components/UndoToast";
import { useFeatures } from "@/hooks/useFeatures";
import { useKeyboardShortcut } from "@/hooks/useKeyboardShortcut";
import { useRealtimeSync } from "@/hooks/useRealtimeSync";
import { useChatStore } from "@/lib/chat";
import { cn } from "@/lib/cn";
import { HOME, tierOf } from "@/lib/navigation";

const ChatPanel = lazy(() =>
  import("@/components/chat/ChatPanel").then((m) => ({
    default: m.ChatPanel,
  })),
);

function Loading() {
  return (
    <div className="flex flex-1 items-center justify-center py-24">
      <Spinner />
    </div>
  );
}

const DB_KEEPALIVE_MS = 4 * 60 * 1000;

export function AppLayout() {
  useRealtimeSync();
  // The periodic health check keeps the database awake.
  useHealthCheck({ query: { refetchInterval: DB_KEEPALIVE_MS } });
  const chatAvailable = useFeatures().chat;

  const isPanelOpen = useChatStore((s) => s.isPanelOpen);
  // A Home page scrolls inside its own panes, never as a whole.
  const home = tierOf(useLocation().pathname) === HOME;

  const togglePanel = useCallback(() => {
    useChatStore.getState().togglePanel();
  }, []);

  useKeyboardShortcut(["cmd", "k"], togglePanel, {
    enabled: chatAvailable,
    inFields: true,
  });

  return (
    <div className="flex h-screen overflow-hidden">
      <a href="#main-content" className="skip-to-content">
        Skip to content
      </a>
      <div className="hidden md:flex">
        <Sidebar />
      </div>
      <div className="relative flex min-w-0 flex-1 flex-col">
        <UndoToastProvider>
          <header className="border-b border-border bg-card px-4 py-2 md:hidden">
            <TierSwitch />
          </header>
          <main
            id="main-content"
            className={cn(
              "min-h-0 min-w-0 flex-1 bg-background pb-16 md:pb-0",
              home ? "flex flex-col overflow-hidden" : "overflow-y-auto",
            )}
          >
            <TokenExpiryBanner />
            <Suspense fallback={<Loading />}>
              <Outlet />
            </Suspense>
          </main>
        </UndoToastProvider>
      </div>
      {chatAvailable &&
        (isPanelOpen ? (
          <div className="hidden w-96 shrink-0 border-l border-border bg-card md:flex">
            <Suspense fallback={<Loading />}>
              <ChatPanel />
            </Suspense>
          </div>
        ) : (
          <ChatEdgeTab />
        ))}
      <BottomNav />
    </div>
  );
}
