import { Loader2, X } from "lucide-react";
import {
  createContext,
  type KeyboardEvent,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { useLocation } from "react-router";
import { errorText } from "@/api/client";
import { Button } from "@/components/Button";
import { IconButton } from "@/components/IconButton";
import { IS_MAC } from "@/components/Kbd";
import { useKeyboardShortcut } from "@/hooks/useKeyboardShortcut";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import { HOME_ROOT } from "@/lib/navigation";

/** Runs an undo; answers whether it undid the write, with the words that say so. */
export type Undo = () => Promise<{ undone: boolean; words: string }>;

/** Shows `message`, with Undo when given; `subject` heads the words of a failed undo. */
type Show = (message: string, undo?: Undo, subject?: string) => void;

interface Toast {
  id: number;
  message: string;
  undo?: Undo;
  subject?: string;
  pending?: boolean;
  failed?: boolean;
}

const WITH_UNDO_MS = 20_000;
const WITHOUT_UNDO_MS = 8_000;

/**
 * Says that a write begins: the toast showing closes, so no Undo runs till the write has
 * its own. It answers the write's own `Show`, whose Undo is left out once a later write
 * has begun, and which says nothing of a saved write once a later one has shown its own.
 */
type Begin = () => Show;

const ToastContext = createContext<{
  show: Show;
  begin: Begin;
  undo: () => void;
} | null>(null);

function useToast() {
  const toast = useContext(ToastContext);
  if (!toast) throw new Error("A toast needs an UndoToastProvider");
  return toast;
}

/** Shows a toast in the shell's one toast; it replaces the one showing. */
export const useUndoToast = (): Show => useToast().show;

/** Begins a write, whose result the toast will say. */
export const useBeginWrite = (): Begin => useToast().begin;

/**
 * The toast's key for a text field, which the shell's leaves alone: Cmd+Z or Ctrl+Z runs
 * the Undo of the toast showing, if it has one. It answers whether `e` is that key.
 */
export function useUndoKey() {
  const { undo } = useToast();
  return (e: KeyboardEvent) => {
    if (e.key !== "z" || !(e.metaKey || e.ctrlKey) || e.shiftKey) return false;
    e.preventDefault();
    undo();
    return true;
  };
}

// A fine pointer stands for a keyboard; a phone has neither.
const HAS_KEYS = window.matchMedia("(pointer: fine)").matches;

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
 * a write that begins, or leaving Home, closes it. It never takes focus; Cmd+Z or Ctrl+Z
 * runs its Undo outside a field or a dialog. It stays 20 seconds with Undo, 8 without,
 * and while the pointer or focus is on it. Only the message is announced.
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

  const show = useCallback<Show>((message, undo, subject) => {
    heading.current =
      lastClicked.current
        ?.closest("section")
        ?.querySelector<HTMLElement>("h2, h3") ?? null;
    counter.current += 1;
    setToast({ id: counter.current, message, undo, subject });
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

  const begun = useRef(0);
  const said = useRef(0);
  const begin = useCallback<Begin>(() => {
    begun.current += 1;
    const own = begun.current;
    dismiss();
    return (message, undo, subject) => {
      // Only a refusal, which has no Undo, takes the place of a later write's toast.
      if (undo && own < said.current) return;
      said.current = own;
      show(message, own === begun.current ? undo : undefined, subject);
    };
  }, [show, dismiss]);

  // Leaving Home closes the toast, and with it the Undo key.
  // It runs before an editor left with the page says what it did not save.
  const { pathname } = useLocation();
  useLayoutEffect(() => {
    if (!pathname.startsWith(HOME_ROOT)) dismiss();
  }, [pathname, dismiss]);

  // A second press before the first settles would send a second undo.
  const undoing = useRef(false);
  const runUndo = useCallback(async () => {
    if (!toast?.undo || undoing.current) return;
    undoing.current = true;
    const { id, undo, subject } = toast;
    const settle = (next: Partial<Toast>) =>
      setToast((t) => (t?.id === id ? { ...t, ...next } : t));
    /** Says what was not undone, where a write begun since has closed the toast. */
    const report = (message: string) => {
      if (shown.current !== id) show(message);
    };
    settle({ pending: true });
    try {
      const { undone, words: message } = await undo();
      settle({ message, undo: undefined, pending: false, failed: false });
      if (!undone) report(message);
    } catch (error) {
      const message = W["toast.undo_failed"](
        subject,
        errorText(error, "") || null,
      );
      settle({ message, pending: false, failed: true });
      report(message);
    } finally {
      undoing.current = false;
    }
  }, [toast, show]);
  // Held in a ref, so a toast draws again nothing that only writes or undoes.
  const latestUndo = useRef(runUndo);
  useLayoutEffect(() => {
    latestUndo.current = runUndo;
  });
  const toasts = useMemo(
    () => ({ show, begin, undo: () => void latestUndo.current() }),
    [show, begin],
  );

  // Undo is gone once it ran; focus on it moves to Close.
  const canUndo = Boolean(toast?.undo);
  useEffect(() => {
    if (!canUndo && focused)
      actionIn(box.current, "dismiss")?.focus({ preventScroll: true });
  }, [canUndo, focused]);

  /** The id of the toast showing. */
  const shown = useRef<number | undefined>(undefined);
  useLayoutEffect(() => {
    shown.current = toast?.id;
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

  useKeyboardShortcut(["cmd", "z"], () => void runUndo(), {
    enabled: canUndo,
  });

  return (
    <ToastContext.Provider value={toasts}>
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
              "toast-enter pointer-events-auto flex w-full max-w-[min(560px,100%)] items-center gap-3 rounded-lg bg-foreground py-1 pr-1 pl-4 text-sm text-background shadow-lg",
          )}
        >
          <p
            role="status"
            aria-live="polite"
            aria-atomic="true"
            className="line-clamp-2 min-w-0 flex-1"
            title={toast?.message}
          >
            {toast?.message}
            {toast?.undo && HAS_KEYS && (
              <span className="sr-only"> {W["toast.hint"](IS_MAC)}</span>
            )}
          </p>
          {toast?.undo && (
            // Not disabled while it runs: a disabled button drops focus.
            <Button
              data-action="undo"
              variant="quiet"
              tone="inverted"
              className="h-8 shrink-0 px-2 font-semibold"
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
              {toast.failed ? W["state.retry"] : W["toast.undo"]}
            </Button>
          )}
          {toast && (
            <IconButton
              data-action="dismiss"
              label={W["toast.close_name"]}
              tooltip={W["toast.close_tip"]}
              tone="inverted"
              icon={X}
              onClick={dismiss}
            />
          )}
        </div>
      </div>
    </ToastContext.Provider>
  );
}
