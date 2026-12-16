import { X } from "lucide-react";
import type { ReactNode } from "react";
import {
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { BottomSheet } from "@/components/BottomSheet";
import { IconButton } from "@/components/IconButton";
import { useIsMobile } from "@/hooks/useIsMobile";
import { cn } from "@/lib/cn";
import { useClickOutside } from "@/lib/use-click-outside";

/**
 * A trigger that opens a popover on desktop and, on phones, a bottom sheet or a
 * full screen with a title bar and a close button.
 */
export function ResponsivePopover({
  trigger,
  triggerLabel,
  triggerClassName,
  disabled = false,
  align = "start",
  children,
  onClose,
  popoverClassName = "min-w-56 overflow-hidden",
  title,
  variant = "sheet",
}: {
  trigger: ReactNode;
  /** aria-label for the trigger button — required when `trigger` has no visible text */
  triggerLabel?: string;
  triggerClassName?: string;
  disabled?: boolean;
  /** The trigger edge the desktop popover lines up with. */
  align?: "start" | "end";
  children: (close: () => void) => ReactNode;
  onClose?: () => void;
  /** Width, padding, and text classes for the desktop popover. */
  popoverClassName?: string;
  /** Header shown in the mobile bottom sheet */
  title?: string;
  /** The phone layout: a bottom sheet, or the full screen for a tall body. */
  variant?: "sheet" | "fullscreen";
}) {
  const [open, setOpen] = useState(false);
  const isMobile = useIsMobile();
  const ref = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const popoverId = useId();

  const close = useCallback(() => {
    setOpen(false);
    onClose?.();
  }, [onClose]);

  // A choice takes its own button away, so focus goes back to the trigger once the
  // popover or sheet is gone, and before a dialog the choice opens: that dialog then
  // returns focus there.
  const refocus = useRef(false);
  const closeToTrigger = useCallback(() => {
    refocus.current = true;
    close();
  }, [close]);
  useLayoutEffect(() => {
    if (open || !refocus.current) return;
    refocus.current = false;
    triggerRef.current?.focus();
  }, [open]);

  useClickOutside(ref, open && !isMobile, close);

  useEffect(() => {
    if (!open || isMobile) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") close();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, isMobile, close]);

  return (
    <div ref={ref} className="relative">
      <button
        ref={triggerRef}
        type="button"
        aria-label={triggerLabel}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={open ? popoverId : undefined}
        disabled={disabled}
        onClick={() => setOpen(!open)}
        className={triggerClassName}
      >
        {trigger}
      </button>

      {open && !isMobile && (
        <div
          id={popoverId}
          role="dialog"
          aria-label={title ?? triggerLabel}
          className={cn(
            "absolute top-full z-50 mt-1.5 rounded-lg border border-border bg-popover shadow-lg",
            align === "start" ? "left-0" : "right-0",
            popoverClassName,
          )}
        >
          {children(closeToTrigger)}
        </div>
      )}

      {open && isMobile && (
        <BottomSheet open={open} onClose={close} variant={variant}>
          {variant === "fullscreen" ? (
            <div className="flex h-full flex-col">
              <div className="flex items-center justify-between border-b border-border-muted py-1 pr-1 pl-4">
                <h2 className="text-sm font-medium text-foreground">{title}</h2>
                <IconButton label="Close" icon={X} onClick={close} />
              </div>
              <div className="min-h-0 flex-1 overflow-y-auto">
                {children(closeToTrigger)}
              </div>
            </div>
          ) : (
            <>
              {title && (
                <p className="mb-3 text-sm font-medium text-foreground">
                  {title}
                </p>
              )}
              <div className="max-h-[60vh] overflow-y-auto">
                {children(closeToTrigger)}
              </div>
            </>
          )}
        </BottomSheet>
      )}
    </div>
  );
}
