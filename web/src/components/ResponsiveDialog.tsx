import type { ReactNode } from "react";
import { useId } from "react";
import { BottomSheet } from "@/components/BottomSheet";
import { Dialog } from "@/components/Dialog";
import { useIsMobile } from "@/hooks/useIsMobile";

/** A titled Dialog on desktop and a BottomSheet at phone width. */
export function ResponsiveDialog({
  open,
  onClose,
  title,
  size = "default",
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  size?: "sm" | "default";
  children: ReactNode;
}) {
  const isMobile = useIsMobile();
  const titleId = useId();
  const body = open && (
    <>
      <h3 id={titleId} className="text-lg font-medium text-foreground">
        {title}
      </h3>
      <div className="mt-4">{children}</div>
    </>
  );
  if (isMobile) {
    return (
      <BottomSheet open={open} onClose={onClose}>
        <div className="max-h-[85dvh] overflow-y-auto pb-5">{body}</div>
      </BottomSheet>
    );
  }
  return (
    <Dialog open={open} onClose={onClose} size={size} aria-labelledby={titleId}>
      {body}
    </Dialog>
  );
}

/** A dialog's buttons: stacked at phone width, in a row on desktop. */
export function DialogActions({ children }: { children: ReactNode }) {
  return (
    <div className="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end sm:gap-3">
      {children}
    </div>
  );
}
