import {
  cloneElement,
  type ReactElement,
  type ReactNode,
  type Ref,
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";
import { createPortal } from "react-dom";
import { InvertedSurface } from "@/components/Kbd";
import {
  portalHost,
  useAnchoredPosition,
} from "@/components/ResponsivePopover";

/** Hides the tooltip shown now, so one shows at a time. */
let hideShown: (() => void) | null = null;

/** Hover this long before the tooltip shows. */
const HOVER_DELAY_MS = 500;

type TriggerProps = {
  ref?: Ref<HTMLElement>;
  onPointerEnter?: (e: unknown) => void;
  onPointerLeave?: (e: unknown) => void;
  onFocus?: (e: unknown) => void;
  onBlur?: (e: unknown) => void;
};

/**
 * Words about a control, shown after a hover of 500 ms or at once on keyboard focus,
 * and hidden on leave, blur or Escape. They describe the control, or with `names`, give
 * an icon-only control its name. The child must be one focusable element.
 */
export function Tooltip({
  content,
  side = "top",
  names = false,
  open: forced,
  children,
}: {
  content: ReactNode;
  side?: "top" | "bottom" | "right";
  /** The words are the control's name, for a control with no other name. */
  names?: boolean;
  /** Shows the tooltip regardless of hover and focus. */
  open?: boolean;
  children: ReactElement<TriggerProps>;
}) {
  const id = useId();
  const [shown, setShown] = useState(false);
  const open = forced ?? shown;
  const anchorRef = useRef<HTMLElement | null>(null);
  const surfaceRef = useRef<HTMLDivElement>(null);
  const timer = useRef<number | undefined>(undefined);
  const position = useAnchoredPosition(
    anchorRef,
    surfaceRef,
    open,
    side,
    "center",
    8,
  );

  useEffect(() => () => window.clearTimeout(timer.current), []);

  const hide = useCallback(() => {
    window.clearTimeout(timer.current);
    setShown(false);
  }, []);

  // A shown tooltip is the topmost layer: Escape hides it and goes no further, and it
  // hides any other shown tooltip.
  useEffect(() => {
    if (!shown) return;
    hideShown?.();
    hideShown = hide;
    const onKeyDown = (e: globalThis.KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.preventDefault();
      e.stopPropagation();
      hide();
    };
    document.addEventListener("keydown", onKeyDown, true);
    return () => {
      document.removeEventListener("keydown", onKeyDown, true);
      if (hideShown === hide) hideShown = null;
    };
  }, [shown, hide]);
  const own = children.props;

  return (
    <>
      {cloneElement(children, {
        ref: (el: HTMLElement | null) => {
          anchorRef.current = el;
          if (typeof own.ref === "function") own.ref(el);
          else if (own.ref) own.ref.current = el;
        },
        [names ? "aria-labelledby" : "aria-describedby"]: id,
        onPointerEnter: (e: unknown) => {
          own.onPointerEnter?.(e);
          window.clearTimeout(timer.current);
          timer.current = window.setTimeout(
            () => setShown(true),
            HOVER_DELAY_MS,
          );
        },
        onPointerLeave: (e: unknown) => {
          own.onPointerLeave?.(e);
          hide();
        },
        onFocus: (e: unknown) => {
          own.onFocus?.(e);
          if (anchorRef.current?.matches(":focus-visible")) setShown(true);
        },
        onBlur: (e: unknown) => {
          own.onBlur?.(e);
          hide();
        },
      } as TriggerProps)}
      {createPortal(
        <div
          ref={surfaceRef}
          id={id}
          role="tooltip"
          hidden={!open}
          style={position}
          className="fixed z-50 max-w-64 rounded-md border border-transparent bg-foreground px-2 py-1 text-xs text-background shadow-lg transition-opacity duration-150 starting:opacity-0 motion-reduce:transition-none"
        >
          <InvertedSurface value>{content}</InvertedSurface>
        </div>,
        portalHost(anchorRef.current),
      )}
    </>
  );
}
