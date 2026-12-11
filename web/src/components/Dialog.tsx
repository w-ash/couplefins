import { X } from "lucide-react";
import { type ReactNode, useId } from "react";
import { errorMessage } from "@/api/client";
import { Button } from "@/components/Button";
import { IconButton } from "@/components/IconButton";
import { InlineError } from "@/components/InlineError";
import { useDialogSync } from "@/hooks/useDialogSync";
import { cn } from "@/lib/cn";

/**
 * A modal with a title and a close button: a bottom sheet on phones, a centered card from `sm` up.
 * The body scrolls under the title, and renders only while open, so a form in it starts fresh.
 * The close button comes last in focus order, so focus opens on the body.
 */
export function Dialog({
  open,
  onClose,
  title,
  subtitle,
  size = "default",
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: ReactNode;
  size?: "sm" | "default";
  children: ReactNode;
}) {
  const dialogRef = useDialogSync(open);
  const titleId = useId();

  return (
    <dialog
      ref={dialogRef}
      onClose={onClose}
      aria-labelledby={titleId}
      className={cn(
        "inset-x-0 top-auto bottom-0 m-0 max-h-[85dvh] w-full max-w-full flex-col overflow-hidden rounded-t-2xl border-t border-border bg-card pb-[max(1.5rem,env(safe-area-inset-bottom))] text-foreground shadow-lg backdrop:bg-black/40 open:flex",
        "sm:inset-0 sm:m-auto sm:max-h-[90dvh] sm:w-[calc(100%-2rem)] sm:rounded-xl sm:border sm:pb-6",
        size === "sm" ? "sm:max-w-sm" : "sm:max-w-lg",
      )}
    >
      {open && (
        <>
          <div className="px-6 pt-6 pr-16 pb-3">
            <h2 id={titleId} className="text-lg font-medium">
              {title}
            </h2>
            {subtitle && (
              <div className="mt-0.5 text-sm text-muted-foreground">
                {subtitle}
              </div>
            )}
          </div>
          <div className="min-h-0 overflow-y-auto px-6 py-1">{children}</div>
          <IconButton
            label="Close"
            icon={X}
            onClick={onClose}
            className="absolute top-4 right-3 sm:top-5 sm:right-4"
          />
        </>
      )}
    </dialog>
  );
}

/** A dialog's buttons, pinned under its body: stacked on phones, in a row from `sm` up. */
export function DialogActions({ children }: { children: ReactNode }) {
  return (
    <div className="sticky bottom-0 mt-3 flex flex-col-reverse gap-2 bg-card pt-3 sm:flex-row sm:items-center sm:justify-end sm:gap-3">
      {children}
    </div>
  );
}

/** A yes-or-no question before an action. It stays open on failure and shows why; closing clears the failure. */
export function ConfirmDialog({
  open,
  onClose,
  title,
  confirmLabel,
  tone = "primary",
  mutation,
  errorFallback = "",
  onConfirm,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  confirmLabel: string;
  tone?: "primary" | "destructive";
  mutation?: { isPending: boolean; error: unknown; reset: () => void };
  errorFallback?: string;
  onConfirm: () => void;
  children: ReactNode;
}) {
  const cancel = () => {
    mutation?.reset();
    onClose();
  };
  return (
    <Dialog open={open} onClose={cancel} title={title} size="sm">
      <p className="text-sm text-muted-foreground">{children}</p>
      {mutation?.error != null && (
        <div className="mt-3">
          <InlineError>
            {errorMessage(mutation.error, errorFallback)}
          </InlineError>
        </div>
      )}
      <DialogActions>
        <Button variant="secondary" onClick={cancel}>
          Cancel
        </Button>
        <Button
          variant={tone}
          loading={mutation?.isPending}
          onClick={onConfirm}
        >
          {confirmLabel}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
