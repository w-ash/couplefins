import { ChevronLeft, Maximize2, X } from "lucide-react";
import { type KeyboardEvent, useEffect, useLayoutEffect, useRef } from "react";
import { useLocation, useNavigate } from "react-router";
import { errorText } from "@/api/client";
import type { RecordResponse } from "@/api/generated/model";
import { IconButton } from "@/components/IconButton";
import { InlineError } from "@/components/InlineError";
import { InlineLoading } from "@/components/PageStates";
import { useKeepFocusIn } from "@/hooks/useKeepFocus";
import { W } from "@/lib/home-words";
import { RecordBody, usePicked } from "./RecordBody";
import { isNotFound, RecordNotFound, shownRecord } from "./RecordMissing";
import {
  isPlainClick,
  OpenRecord,
  type PanelState,
  type RecordLink,
  recordPath,
  useRecord,
} from "./record";
import { RecordWriteProvider } from "./useRecordWrite";

/** Whether the last thing the person did was a key, not a pointer. */
let keyed = false;
if (typeof window !== "undefined") {
  window.addEventListener("keydown", () => (keyed = true), true);
  window.addEventListener("pointerdown", () => (keyed = false), true);
}

/**
 * Moves focus, as the panel closes, to the open row's title, else a table's first,
 * else the page's heading (which takes focus by script only).
 */
function focusAfterClose() {
  const control =
    document.querySelector<HTMLElement>(
      '[aria-current="true"] :is(a[href], button)',
    ) ?? document.querySelector<HTMLElement>("main table th a[href]");
  const heading = document.querySelector<HTMLElement>("main h1");
  if (!control) heading?.setAttribute("tabindex", "-1");
  (control ?? heading)?.focus({ preventScroll: true });
}

/**
 * The record beside a list: a 480 px column with Back (for a record opened from a link
 * in the panel), Open page and Close over one scrolling body. A change shows in place;
 * only the first load of a record shows a spinner.
 */
export function RecordPanel({
  link,
  onClose,
  onOpen,
  depth = 0,
}: {
  link: RecordLink;
  onClose: () => void;
  /**
   * Opens a related record, one step deeper. `backTitle`, this record's title, goes in
   * the new location's state (`PanelState`), so its Back reads it after a reload.
   */
  onOpen: (link: RecordLink, backTitle: string) => void;
  /** How many records deep the panel is; above 0 it shows Back. */
  depth?: number;
}) {
  const query = useRecord(link);
  const record = shownRecord(query);
  const navigate = useNavigate();
  const aside = useRef<HTMLElement>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const title = useRef<HTMLHeadingElement>(null);
  useKeepFocusIn(aside, title);
  const [picked, setPicked] = usePicked(link.id);
  const state = useLocation().state as PanelState;
  const backTitle = depth > 0 ? state?.backTitle : undefined;
  // Focus moves to the new record when the person opened it by key or from the panel.
  const moveFocus = useRef(keyed);

  const linkKey = `${link.kind}:${link.id}`;
  // A swap starts at the top of the new record.
  const shownKey = useRef<string | null>(null);
  useLayoutEffect(() => {
    if (shownKey.current === linkKey) return;
    shownKey.current = linkKey;
    if (scroller.current) scroller.current.scrollTop = 0;
    moveFocus.current ||= keyed;
  }, [linkKey]);
  useEffect(() => {
    if (!moveFocus.current) return;
    const target = record ? title.current : aside.current;
    target?.focus({ preventScroll: true });
    if (record) moveFocus.current = false;
  }, [record]);

  const open = (next: RecordLink) => {
    moveFocus.current = true;
    onOpen(next, record?.title ?? "");
  };
  const back = () => {
    moveFocus.current = true;
    navigate(-1);
  };
  const close = () => {
    const inside = aside.current?.contains(document.activeElement);
    onClose();
    if (inside) focusAfterClose();
  };
  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key !== "Escape" || e.defaultPrevented) return;
    if ((e.target as Element).closest("dialog")) return;
    e.preventDefault();
    close();
  };

  const path = recordPath(link);
  return (
    <aside
      ref={aside}
      tabIndex={-1}
      aria-label={W["record.panel_name"]}
      onKeyDown={onKeyDown}
      className="flex h-full w-full shrink-0 flex-col md:w-120 border-l border-border bg-card outline-none transition-[opacity,translate] duration-200 ease-out starting:translate-x-6 starting:opacity-0 motion-reduce:transition-none"
    >
      <div
        ref={scroller}
        className="min-h-0 flex-1 overflow-y-auto overscroll-contain"
      >
        <div className="sticky top-0 z-[2] flex items-center gap-2 border-b border-border-muted bg-card px-4 py-2.5">
          {backTitle && (
            <button
              type="button"
              onClick={back}
              aria-label={W["record.back_name"](backTitle)}
              title={backTitle}
              className="inline-flex h-8 min-w-0 max-w-60 items-center gap-1 rounded-md px-1.5 text-sm font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <ChevronLeft aria-hidden className="size-4 shrink-0" />
              <span className="truncate">{backTitle}</span>
            </button>
          )}
          <span className="flex-1" />
          {path && record && (
            <IconButton
              to={path}
              onClick={(e) => {
                if (!isPlainClick(e)) return;
                e.preventDefault();
                navigate(path, { replace: true });
              }}
              label={W["record.open_page_name"](record.title)}
              tooltip={W["record.open_page_tip"]}
              icon={Maximize2}
            />
          )}
          <IconButton
            label={W["record.close_name"]}
            tooltip={W["record.close_tip"]}
            icon={X}
            onClick={close}
          />
        </div>
        <div className="px-5 pt-4 pb-7">
          <PanelContent
            kind={link.kind}
            query={query}
            record={record}
            titleRef={title}
            onOpen={open}
            picked={picked}
            onPick={setPicked}
          />
        </div>
      </div>
    </aside>
  );
}

function PanelContent({
  kind,
  query,
  record,
  titleRef,
  onOpen,
  picked,
  onPick,
}: {
  kind: RecordLink["kind"];
  query: ReturnType<typeof useRecord>;
  record: RecordResponse | undefined;
  titleRef: React.Ref<HTMLHeadingElement>;
  onOpen: (link: RecordLink) => void;
  picked: string[];
  onPick: (picked: string[]) => void;
}) {
  if (record) {
    return (
      <OpenRecord value={onOpen}>
        <RecordWriteProvider key={record.id}>
          <RecordBody
            record={record}
            frame="panel"
            titleRef={titleRef}
            picked={picked}
            onPick={onPick}
          />
        </RecordWriteProvider>
      </OpenRecord>
    );
  }
  if (query.isError && isNotFound(query.error)) {
    return <RecordNotFound kind={kind} size="compact" />;
  }
  if (query.isError) {
    return (
      <InlineError onRetry={() => void query.refetch()}>
        {errorText(query.error, W["state.error"])}
      </InlineError>
    );
  }
  return <InlineLoading quiet label={W["state.loading_name"]} />;
}
