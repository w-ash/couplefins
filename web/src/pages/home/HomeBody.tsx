import type { ReactNode } from "react";
import { useLocation, useNavigate } from "react-router";
import { RecordPanel } from "@/components/home/record/RecordPanel";
import {
  type HomeState,
  linkOfPath,
  type RecordLink,
  recordPath,
} from "@/components/home/record/record";
import { useFeatures } from "@/hooks/useFeatures";
import { useAddressLocation } from "@/hooks/useSearchParam";
import { useChatStore } from "@/lib/chat";
import { cn } from "@/lib/cn";

/**
 * The record panel of the page: the record the address names when its state holds the
 * list under it, and the ways to open, close and follow it. A row opens its record at
 * depth 0 over the page's own location; a link in the panel goes one deeper over the
 * same list; Close goes back to the list.
 */
export function usePanel() {
  const navigate = useNavigate();
  const here = useLocation();
  const address = useAddressLocation() ?? here;
  const state = address.state as HomeState;
  const background = state?.background ?? null;
  const link = background ? linkOfPath(address.pathname) : null;
  const go = (to: RecordLink, next: NonNullable<HomeState>) => {
    const path = recordPath(to);
    if (path) navigate(path, { state: next });
  };
  return {
    link,
    depth: state?.depth ?? 0,
    backTitle: state?.backTitle,
    open: (to: RecordLink) =>
      go(to, { background: background ?? here, depth: 0 }),
    follow: (to: RecordLink, backTitle: string) =>
      background &&
      go(to, { background, depth: (state?.depth ?? 0) + 1, backTitle }),
    close: () =>
      background &&
      navigate({
        pathname: background.pathname,
        search: background.search,
        hash: background.hash,
      }),
  };
}

/**
 * A Home page's body: its pane, then the record panel when one is open. The panel is
 * 480 px beside the pane, over the pane's right side under 1188 px, and hidden (still
 * mounted) while the chat is open under 1920 px.
 */
export function HomeBody({ children }: { children: ReactNode }) {
  const panel = usePanel();
  const chatOpen = useChatStore((s) => s.isPanelOpen);
  const chat = useFeatures().chat && chatOpen;
  return (
    <div className="relative flex min-h-0 flex-1">
      {children}
      {panel.link && (
        <div
          className={cn(
            "flex shrink-0 max-[1187px]:absolute max-[1187px]:inset-y-0 max-[1187px]:right-0 max-[1187px]:z-30 max-[1187px]:shadow-lg",
            chat && "max-[1919px]:hidden",
          )}
        >
          <RecordPanel
            link={panel.link}
            depth={panel.depth}
            backTitle={panel.backTitle}
            onClose={panel.close}
            onOpen={panel.follow}
          />
        </div>
      )}
    </div>
  );
}
