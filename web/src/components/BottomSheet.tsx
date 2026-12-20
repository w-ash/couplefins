import type { ReactNode } from "react";
import { useDialogSync } from "@/hooks/useDialogSync";

export function BottomSheet({
  open,
  onClose,
  variant = "sheet",
  label,
  children,
}: {
  open: boolean;
  /** Runs as it closes, told whether the Escape key or the phone's Back closed it. */
  onClose: (escaped: boolean) => void;
  variant?: "sheet" | "fullscreen";
  /** The sheet's name. */
  label?: string;
  children: ReactNode;
}) {
  const dialogRef = useDialogSync(open);

  const shared =
    "z-50 m-0 w-full max-w-full bg-popover p-0 shadow-lg backdrop:bg-black/20";
  const isFullscreen = variant === "fullscreen";

  return (
    // biome-ignore lint/a11y/useKeyWithClickEvents: Escape closes a modal dialog already.
    <dialog
      ref={dialogRef}
      onCancel={(e) => {
        e.preventDefault();
        onClose(true);
      }}
      onClose={() => onClose(false)}
      // A press on the backdrop, which is the dialog itself, closes it.
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose(false);
      }}
      aria-label={label}
      className={
        isFullscreen
          ? `fixed inset-0 h-full max-h-full ${shared}`
          : `fixed inset-auto bottom-0 left-0 right-0 rounded-t-2xl border-t border-border ${shared}`
      }
    >
      <div
        className={
          isFullscreen ? "h-full" : "px-4 pb-[env(safe-area-inset-bottom)] pt-3"
        }
      >
        {!isFullscreen && (
          <div className="mb-3 flex justify-center">
            <div className="h-1 w-8 rounded-full bg-muted-foreground/30" />
          </div>
        )}
        {children}
      </div>
    </dialog>
  );
}
