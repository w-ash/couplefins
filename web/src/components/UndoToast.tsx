import { Loader2, X } from "lucide-react";
import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import { useLocation } from "react-router";
import { errorText } from "@/api/client";
import { Button } from "@/components/Button";
import { IconButton } from "@/components/IconButton";
import { cn } from "@/lib/cn";
import { HOME_ROOT } from "@/lib/navigation";

/** Runs an undo; resolves to the words that replace the toast's message. */
export type Undo = () => Promise<string>;

type Show = (message: string, undo?: Undo) => void;

interface Toast {
  id: number;
  message: string;
  undo?: Undo;
  pending?: boolean;
  failed?: boolean;
}

const WITH_UNDO_MS = 20_000;
const WITHOUT_UNDO_MS = 8_000;
const FAILED = "Could not undo it.";

const ShowContext = createContext<Show | null>(null);

/** Shows a toast in the shell's one toast; it replaces the one showing. */
export function useUndoToast(): Show {
  const show = useContext(ShowContext);
  if (!show) throw new Error("useUndoToast needs an UndoToastProvider");
  return show;
}

const IS_MAC = /Mac|iPhone|iPad/.test(navigator.userAgent);
// A fine pointer stands for a keyboard; a phone has neither.
const HAS_KEYS = window.matchMedia("(pointer: fine)").matches;
const SHORTCUT = `Press ${IS_MAC ? "⌘Z" : "Ctrl+Z"} to undo.`;

/** Whether a keystroke here belongs to the field, for its own undo, or to a dialog. */
function keyBelongsElsewhere(target: EventTarget | null): boolean {
  if (document.querySelector("dialog[open]")) return true;
  return (
    target instanceof HTMLElement &&
    (target.isContentEditable ||
      ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName))
  );
}

function lifetime(toast: Toast): number {
  if (toast.pending) return Number.POSITIVE_INFINITY;
  return toast.undo ? WITH_UNDO_MS : WITHOUT_UNDO_MS;
}

/** The toast's button for `action`. */
function actionIn(box: HTMLElement | null, action: string) {
  return box?.querySelector<HTMLElement>(`[data-action="${action}"]`);
}

/** Focuses `element`, a heading included, without a scroll. */
function focusQuietly(element: HTMLElement) {
  if (
    !element.matches("a[href], button, input, select, textarea, [tabindex]")
  ) {
    element.setAttribute("tabindex", "-1");
  }
  element.focus({ preventScroll: true });
}

/**
 * The shell's one toast, at the bottom centre of `children`, above the phone tabs:
 * what a change did, with Undo while it can run. A new toast replaces the one showing;
 * leaving Home closes it. Its Undo takes focus without a scroll; Cmd+Z or Ctrl+Z runs
 * it outside a field or a dialog. It stays 20 seconds with Undo, 8 without, and while
 * the pointer or focus is on it. Only the message is announced.
 */
export function UndoToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<Toast | null>(null);
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  // Where focus goes when the toast closes with focus in it: where focus was before
  // it entered, else the heading of the section the change came from, else the page's.
  const before = useRef<HTMLElement | null>(null);
  const lastClicked = useRef<Element | null>(null);
  const heading = useRef<HTMLElement | null>(null);
  const left = useRef(0);
  const counter = useRef(0);

  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (e.target instanceof Element) lastClicked.current = e.target;
    };
    document.addEventListener("click", onClick, true);
    return () => document.removeEventListener("click", onClick, true);
  }, []);

  const show = useCallback<Show>((message, undo) => {
    heading.current =
      lastClicked.current
        ?.closest("section")
        ?.querySelector<HTMLElement>("h2, h3") ?? null;
    counter.current += 1;
    setToast({ id: counter.current, message, undo });
  }, []);

  const dismiss = useCallback(() => {
    if (box.current?.contains(document.activeElement)) {
      const back = [before.current, heading.current].find(
        (element) => element?.isConnected,
      );
      const page = document.querySelector<HTMLElement>("main h1");
      const target = back ?? page;
      if (target) focusQuietly(target);
    }
    setToast(null);
    setFocused(false);
    setHovered(false);
  }, []);

  // Leaving Home closes the toast, and with it the Undo key.
  const { pathname } = useLocation();
  useEffect(() => {
    if (!pathname.startsWith(HOME_ROOT)) dismiss();
  }, [pathname, dismiss]);

  const runUndo = useCallback(async () => {
    if (!toast?.undo || toast.pending) return;
    const { id, undo } = toast;
    const settle = (next: Partial<Toast>) =>
      setToast((t) => (t?.id === id ? { ...t, ...next } : t));
    settle({ pending: true });
    try {
      settle({
        message: await undo(),
        undo: undefined,
        pending: false,
        failed: false,
      });
    } catch (error) {
      settle({
        message: errorText(error, FAILED),
        pending: false,
        failed: true,
      });
    }
  }, [toast]);

  // A new toast's Undo takes focus, without a scroll: the tap that made it often took
  // its own control away.
  const shownId = toast?.id;
  useEffect(() => {
    if (shownId !== undefined)
      actionIn(box.current, "undo")?.focus({ preventScroll: true });
  }, [shownId]);

  // Undo is gone once it ran; focus on it moves to Dismiss.
  const canUndo = Boolean(toast?.undo);
  useEffect(() => {
    if (!canUndo && focused)
      actionIn(box.current, "dismiss")?.focus({ preventScroll: true });
  }, [canUndo, focused]);

  useEffect(() => {
    if (toast) left.current = lifetime(toast);
  }, [toast]);
  useEffect(() => {
    if (!toast || hovered || focused || !Number.isFinite(left.current)) return;
    const started = Date.now();
    const timer = setTimeout(dismiss, left.current);
    return () => {
      clearTimeout(timer);
      left.current -= Date.now() - started;
    };
  }, [toast, hovered, focused, dismiss]);

  useEffect(() => {
    if (!canUndo) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() !== "z" || !(e.metaKey || e.ctrlKey)) return;
      if (e.shiftKey || e.altKey || keyBelongsElsewhere(e.target)) return;
      e.preventDefault();
      void runUndo();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [canUndo, runUndo]);

  return (
    <ShowContext.Provider value={show}>
      {children}
      <div className="pointer-events-none absolute inset-x-0 bottom-[calc(4.5rem+env(safe-area-inset-bottom))] z-[45] flex justify-center px-4 md:bottom-6">
        {/* Always drawn, so its live region is in place before a message arrives. */}
        {/* biome-ignore lint/a11y/noStaticElementInteractions: hover and focus only pause the timer */}
        <div
          ref={box}
          onMouseEnter={() => setHovered(true)}
          onMouseLeave={() => setHovered(false)}
          onFocus={(e) => {
            if (!box.current?.contains(e.relatedTarget)) {
              before.current = e.relatedTarget as HTMLElement | null;
            }
            setFocused(true);
          }}
          onBlur={(e) => {
            if (!box.current?.contains(e.relatedTarget)) setFocused(false);
          }}
          onKeyDown={(e) => {
            if (e.key === "Escape") dismiss();
          }}
          className={cn(
            toast &&
              "toast-enter pointer-events-auto flex w-full max-w-[min(560px,100%)] items-center gap-3 rounded-lg border border-border bg-card py-1 pr-1 pl-4 text-sm shadow-sm",
          )}
        >
          <p
            role="status"
            aria-live="polite"
            aria-atomic="true"
            className="line-clamp-2 min-w-0 flex-1 text-foreground"
            title={toast?.message}
          >
            {toast?.message}
            {toast?.undo && HAS_KEYS && (
              <span className="sr-only"> {SHORTCUT}</span>
            )}
          </p>
          {toast?.undo && (
            // Not disabled while it runs: a disabled button drops focus.
            <Button
              data-action="undo"
              variant="quiet"
              tone="primary"
              className="shrink-0 px-2 font-medium"
              icon={
                toast.pending && (
                  <Loader2 className="size-4 animate-spin" aria-hidden />
                )
              }
              onClick={() => void runUndo()}
              aria-disabled={toast.pending || undefined}
              aria-busy={toast.pending || undefined}
              aria-keyshortcuts="Meta+Z Control+Z"
            >
              {toast.failed ? "Try again" : "Undo"}
            </Button>
          )}
          {toast && (
            <IconButton
              data-action="dismiss"
              label="Dismiss"
              icon={X}
              onClick={dismiss}
            />
          )}
        </div>
      </div>
    </ShowContext.Provider>
  );
}
