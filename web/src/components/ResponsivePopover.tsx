import { X } from "lucide-react";
import type {
  CSSProperties,
  KeyboardEvent as ReactKeyboardEvent,
  ReactNode,
  RefObject,
} from "react";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { createPortal } from "react-dom";
import { BottomSheet } from "@/components/BottomSheet";
import { IconButton } from "@/components/IconButton";
import { Tooltip } from "@/components/Tooltip";
import { useIsMobile } from "@/hooks/useIsMobile";
import { useRovingFocus } from "@/hooks/useRovingFocus";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";

type SurfaceSide = "top" | "bottom" | "right";
type SurfaceAlign = "start" | "center" | "end";
type Point = { top: number; left: number };

/** Space kept between a surface and the viewport's edge. */
const EDGE = 8;

/**
 * Where a surface goes beside its anchor, in viewport px. It takes `side`, and flips to
 * the other side when it would cross the viewport's edge and fits there; one that fits on
 * neither covers the anchor. Along the side
 * it lines up with the anchor's `align` edge, flipped and clamped the same way.
 */
export function placeSurface(
  anchor: DOMRect,
  surface: { width: number; height: number },
  side: SurfaceSide,
  align: SurfaceAlign,
  gap: number,
  viewport: { width: number; height: number },
): Point {
  const { width: w, height: h } = surface;
  const clamp = (value: number, size: number, room: number) =>
    Math.max(EDGE, Math.min(value, room - EDGE - size));

  if (side === "right") {
    const right = anchor.right + gap;
    const left = anchor.left - gap - w;
    const flip = right + w > viewport.width - EDGE && left >= EDGE;
    return {
      left: flip ? left : right,
      top: clamp(anchor.top + (anchor.height - h) / 2, h, viewport.height),
    };
  }

  const below = anchor.bottom + gap;
  const above = anchor.top - gap - h;
  const fitsBelow = below + h <= viewport.height - EDGE;
  const fitsAbove = above >= EDGE;
  const onBottom =
    side === "bottom" ? fitsBelow || !fitsAbove : !(fitsAbove || !fitsBelow);

  const atStart = anchor.left;
  const atEnd = anchor.right - w;
  let left = anchor.left + (anchor.width - w) / 2;
  if (align === "start") {
    left =
      atStart + w > viewport.width - EDGE && atEnd >= EDGE ? atEnd : atStart;
  } else if (align === "end") {
    left =
      atEnd < EDGE && atStart + w <= viewport.width - EDGE ? atStart : atEnd;
  }
  return {
    top: clamp(onBottom ? below : above, h, viewport.height),
    left: clamp(left, w, viewport.width),
  };
}

/**
 * The fixed position of `surface` beside `anchor` while `open`, measured before paint
 * and again on any scroll, a resize of the window, or a resize of the surface. Until
 * measured, the surface is hidden.
 */
export function useAnchoredPosition(
  anchor: RefObject<HTMLElement | null>,
  surface: RefObject<HTMLElement | null>,
  open: boolean,
  side: SurfaceSide,
  align: SurfaceAlign,
  gap: number,
): CSSProperties {
  const [point, setPoint] = useState<Point | null>(null);

  const measure = useCallback(() => {
    const a = anchor.current;
    const s = surface.current;
    if (!a || !s) return;
    const next = placeSurface(
      a.getBoundingClientRect(),
      { width: s.offsetWidth, height: s.offsetHeight },
      side,
      align,
      gap,
      {
        width: document.documentElement.clientWidth,
        height: document.documentElement.clientHeight,
      },
    );
    setPoint((prev) =>
      prev?.top === next.top && prev.left === next.left ? prev : next,
    );
  }, [anchor, surface, side, align, gap]);

  useLayoutEffect(() => {
    if (!open) {
      setPoint(null);
      return;
    }
    measure();
    window.addEventListener("scroll", measure, true);
    window.addEventListener("resize", measure);
    const observer = new ResizeObserver(measure);
    if (surface.current) observer.observe(surface.current);
    return () => {
      window.removeEventListener("scroll", measure, true);
      window.removeEventListener("resize", measure);
      observer.disconnect();
    };
  }, [open, measure, surface]);

  return point ?? { top: 0, left: 0, visibility: "hidden" };
}

/** Where a floating surface mounts: in the open modal dialog that holds its anchor, else the body. */
export function portalHost(anchor: HTMLElement | null): HTMLElement {
  return anchor?.closest("dialog") ?? document.body;
}

const PopoverContext = createContext<{
  /** Closes the popover and returns focus to its trigger. */
  close: () => void;
  /** Moves focus to the surface itself, so no item looks chosen. */
  release: () => void;
} | null>(null);

/** The popover around the caller, if any. */
export function usePopover() {
  return useContext(PopoverContext);
}

type PopoverRole = "dialog" | "menu" | "listbox";

const ITEMS = {
  menu: '[role="menuitem"], [role="menuitemradio"], [role="menuitemcheckbox"]',
  listbox: '[role="option"]',
} as const;
const CHOSEN = {
  menu: '[aria-checked="true"]',
  listbox: '[aria-selected="true"]',
} as const;
/** The container of a dialog, which has no items to move among. */
const NO_ITEMS: RefObject<HTMLElement | null> = { current: null };
const FOCUSABLE =
  "a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]";

/**
 * The controls Tab reaches inside `root`, in order: no negative tabindex, and of each
 * radio group only its checked radio (or its first, when none is checked).
 */
function tabbables(root: HTMLElement): HTMLElement[] {
  const all = [...root.querySelectorAll<HTMLElement>(FOCUSABLE)].filter(
    (el) => el.tabIndex >= 0,
  );
  return all.filter((el) => {
    if (!(el instanceof HTMLInputElement) || el.type !== "radio" || !el.name)
      return true;
    const group = all.filter(
      (o): o is HTMLInputElement =>
        o instanceof HTMLInputElement &&
        o.type === "radio" &&
        o.name === el.name,
    );
    return el === (group.find((o) => o.checked) ?? group[0]);
  });
}

/**
 * A popover beside its trigger; on phones a bottom sheet or a full screen with a title
 * bar and a close button.
 *
 * On desktop it mounts in a portal at a fixed position, so no clipping box cuts it, and
 * flips when it would cross the viewport's edge. Opening moves focus in: a menu or
 * listbox to its chosen item, else its first; a dialog to `initialFocus`, else its first
 * control. A change of `role` while open moves focus in again. Escape closes it, returns
 * focus to the trigger, and stops there. No focus it moves scrolls the page.
 */
export function ResponsivePopover({
  trigger,
  triggerLabel,
  triggerClassName,
  triggerTitle,
  className,
  tooltip,
  disabled = false,
  busy = false,
  role = "dialog",
  align = "start",
  initialFocus,
  children,
  onClose,
  popoverClassName = role === "dialog"
    ? "min-w-56 overflow-hidden"
    : "min-w-56 max-w-80 p-1",
  title,
  variant = "sheet",
}: {
  /** The trigger button's content. */
  trigger: ReactNode;
  /** aria-label for the trigger button — required when `trigger` has no visible text */
  triggerLabel?: string;
  triggerClassName?: string;
  /** The trigger's full words, where its content may be cut. */
  triggerTitle?: string;
  /** Classes of the trigger's box. */
  className?: string;
  /** Words about the trigger button, in its tooltip. */
  tooltip?: ReactNode;
  disabled?: boolean;
  /** What it chose is being saved: the trigger keeps focus and opens nothing. */
  busy?: boolean;
  /** The surface's role, also the trigger's `aria-haspopup`. */
  role?: PopoverRole;
  /** The trigger edge the desktop popover lines up with. */
  align?: "start" | "end";
  /** A dialog's first focus, in place of its first control. */
  initialFocus?: RefObject<HTMLElement | null>;
  children: (close: () => void) => ReactNode;
  /** Runs as it closes, told whether Escape closed it. */
  onClose?: (escaped: boolean) => void;
  /** Width, padding, and text classes for the desktop popover. */
  popoverClassName?: string;
  /** The surface's name, and the header of the phone's sheet. */
  title?: string;
  /** The phone layout: a bottom sheet, or the full screen for a tall body. */
  variant?: "sheet" | "fullscreen";
}) {
  const [open, setOpenState] = useState(false);
  const isMobile = useIsMobile();
  const triggerRef = useRef<HTMLButtonElement>(null);
  const surfaceRef = useRef<HTMLDivElement>(null);
  const sheetMenuRef = useRef<HTMLDivElement>(null);
  const popoverId = useId();
  const desktopOpen = open && !isMobile;
  const position = useAnchoredPosition(
    triggerRef,
    surfaceRef,
    desktopOpen,
    "bottom",
    align,
    6,
  );
  const placed = position.visibility !== "hidden";
  const moveAmongItems = useRovingFocus(
    role === "dialog" ? NO_ITEMS : isMobile ? sheetMenuRef : surfaceRef,
    role === "dialog" ? "" : ITEMS[role],
    { typeahead: true },
  );

  const close = useCallback(
    (escaped = false) => {
      setOpenState(false);
      onClose?.(escaped);
    },
    [onClose],
  );

  // A choice takes its own button away, so focus goes back to the trigger once the
  // popover or sheet is gone, and before a dialog the choice opens: that dialog then
  // returns focus there.
  const refocus = useRef(false);
  const closeToTrigger = useCallback(
    (escaped = false) => {
      refocus.current = true;
      close(escaped);
    },
    [close],
  );
  const choose = useCallback(() => closeToTrigger(), [closeToTrigger]);
  useLayoutEffect(() => {
    if (open || !refocus.current) return;
    refocus.current = false;
    triggerRef.current?.focus({ preventScroll: true });
  }, [open]);

  const movedIn = useRef<PopoverRole | null>(null);
  useEffect(() => {
    if (!open) {
      movedIn.current = null;
      return;
    }
    const body = isMobile ? sheetMenuRef.current : surfaceRef.current;
    if (movedIn.current === role || !body || (!isMobile && !placed)) return;
    movedIn.current = role;
    const target =
      role === "dialog"
        ? (initialFocus?.current ?? tabbables(body)[0] ?? body)
        : (body.querySelector<HTMLElement>(
            `:is(${ITEMS[role]}):is(${CHOSEN[role]})`,
          ) ?? body.querySelector<HTMLElement>(ITEMS[role]));
    target?.focus({ preventScroll: true });
  }, [open, isMobile, placed, role, initialFocus]);

  // A press in a popover nested in this one's body reaches the surface through React's
  // tree, not the DOM's, so the surface marks it before the document sees it.
  const pressedInside = useRef(false);
  useEffect(() => {
    if (!desktopOpen) return;
    const onMouseDown = (e: MouseEvent) => {
      const inside =
        pressedInside.current ||
        (e.target instanceof Node && triggerRef.current?.contains(e.target));
      pressedInside.current = false;
      if (!inside) close();
    };
    // Escape inside the surface is the surface's own; this covers focus left outside it.
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !e.defaultPrevented) closeToTrigger(true);
    };
    document.addEventListener("mousedown", onMouseDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onMouseDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [desktopOpen, close, closeToTrigger]);

  /** Closes as focus leaves, with focus on the trigger so the Tab moves on from there. */
  const leave = () => {
    triggerRef.current?.focus({ preventScroll: true });
    close();
  };

  const onSurfaceKeyDown = (e: ReactKeyboardEvent<HTMLElement>) => {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      closeToTrigger(true);
    } else if (role !== "dialog") {
      if (e.key === "Tab") leave();
      else moveAmongItems(e);
    } else if (e.key === "Tab") {
      const controls = tabbables(e.currentTarget);
      const edge = e.shiftKey ? controls[0] : controls.at(-1);
      if (controls.length > 0 && document.activeElement !== edge) return;
      if (e.shiftKey) e.preventDefault();
      leave();
    }
  };

  const release = () =>
    (isMobile ? sheetMenuRef : surfaceRef).current?.focus({
      preventScroll: true,
    });

  const label = title ?? triggerLabel;
  const body = (
    <PopoverContext value={{ close: choose, release }}>
      {children(choose)}
    </PopoverContext>
  );
  const sheetBody =
    role === "dialog" ? (
      // The sheet keeps Tab inside itself.
      // biome-ignore lint/a11y/noStaticElementInteractions: it only hears Escape.
      <div
        ref={sheetMenuRef}
        className="contents"
        onKeyDown={(e) => {
          if (e.key === "Escape") onSurfaceKeyDown(e);
        }}
      >
        {body}
      </div>
    ) : (
      // biome-ignore lint/a11y/useAriaPropsSupportedByRole: the role prop is menu or listbox, named by aria-label.
      // biome-ignore lint/a11y/noStaticElementInteractions: the role prop makes it a menu or listbox.
      <div
        ref={sheetMenuRef}
        role={role}
        tabIndex={-1}
        className="outline-none"
        aria-label={label}
        onKeyDown={onSurfaceKeyDown}
      >
        {body}
      </div>
    );

  const button = (
    <button
      ref={triggerRef}
      type="button"
      aria-label={triggerLabel}
      aria-haspopup={role}
      aria-expanded={open}
      aria-controls={open ? popoverId : undefined}
      aria-busy={busy || undefined}
      title={triggerTitle}
      disabled={disabled}
      onClick={() => {
        if (open) close();
        else if (!busy) setOpenState(true);
      }}
      onKeyDown={(e) => {
        if (e.key === "ArrowDown" && !e.altKey && role !== "dialog" && !open) {
          e.preventDefault();
          if (!busy) setOpenState(true);
        }
      }}
      className={triggerClassName}
    >
      {trigger}
    </button>
  );
  return (
    <>
      <div className={className}>
        {tooltip ? <Tooltip content={tooltip}>{button}</Tooltip> : button}
      </div>

      {desktopOpen &&
        createPortal(
          // biome-ignore lint/a11y/useAriaPropsSupportedByRole: the role prop is dialog, menu or listbox, named by aria-label.
          // biome-ignore lint/a11y/noStaticElementInteractions: the role prop makes it a dialog, menu or listbox.
          <div
            ref={surfaceRef}
            id={popoverId}
            role={role}
            aria-label={label}
            tabIndex={-1}
            onKeyDown={onSurfaceKeyDown}
            onMouseDown={() => {
              pressedInside.current = true;
            }}
            style={position}
            className={cn(
              "fixed z-50 rounded-lg border border-border bg-popover text-popover-foreground shadow-lg outline-none dark:border-input",
              popoverClassName,
            )}
          >
            {body}
          </div>,
          portalHost(triggerRef.current),
        )}

      {open && isMobile && (
        <BottomSheet
          open={open}
          onClose={closeToTrigger}
          variant={variant}
          label={label}
        >
          {variant === "fullscreen" ? (
            <div className="flex h-full flex-col">
              <div className="flex items-center justify-between border-b border-border-muted py-1 pr-1 pl-4">
                <h2 className="text-sm font-medium text-foreground">{title}</h2>
                <IconButton
                  label={W["popover.close_name"]}
                  icon={X}
                  onClick={choose}
                />
              </div>
              <div className="min-h-0 flex-1 overflow-y-auto p-1">
                {sheetBody}
              </div>
            </div>
          ) : (
            <>
              {title && (
                <p
                  className={cn(
                    "mb-3 text-sm font-medium text-foreground",
                    role !== "dialog" && "px-2",
                  )}
                >
                  {title}
                </p>
              )}
              {/* Room for focus rings, which the scroll box would clip, and above the screen's edge. */}
              <div className="-mx-1 max-h-[60vh] overflow-y-auto px-1 pt-1 pb-4">
                {sheetBody}
              </div>
            </>
          )}
        </BottomSheet>
      )}
    </>
  );
}
