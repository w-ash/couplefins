import type { ReactNode } from "react";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { BottomSheet } from "@/components/BottomSheet";
import { useIsMobile } from "@/hooks/useIsMobile";
import { cn } from "@/lib/cn";
import { useClickOutside } from "@/lib/use-click-outside";

/** A trigger that opens a popover on desktop and a bottom sheet on phones. */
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
}) {
  const [open, setOpen] = useState(false);
  const isMobile = useIsMobile();
  const ref = useRef<HTMLDivElement>(null);
  const popoverId = useId();

  const close = useCallback(() => {
    setOpen(false);
    onClose?.();
  }, [onClose]);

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
          {children(close)}
        </div>
      )}

      {open && isMobile && (
        <BottomSheet open={open} onClose={close}>
          {title && (
            <p className="mb-3 text-sm font-medium text-foreground">{title}</p>
          )}
          <div className="max-h-[60vh] overflow-y-auto">{children(close)}</div>
        </BottomSheet>
      )}
    </div>
  );
}
