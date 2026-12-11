import { X } from "lucide-react";
import {
  type FormEvent,
  type ReactNode,
  useEffect,
  useId,
  useRef,
} from "react";
import { Button } from "@/components/Button";
import { FormError } from "@/components/form";
import { IconButton } from "@/components/IconButton";
import { useDialogSync } from "@/hooks/useDialogSync";
import { cn } from "@/lib/cn";

const FIELD =
  "input:not([type=hidden]):not(:disabled), select:not(:disabled), textarea:not(:disabled)";

/**
 * A modal with a title and a close button: a bottom sheet on phones, a centered card from `sm` up.
 * The body scrolls under the title, and renders only while open, so a form in it starts fresh.
 * Opening focuses the body's element marked `data-autofocus`, else its first field.
 * The close button comes last in focus order.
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
  const bodyRef = useRef<HTMLDivElement>(null);
  const titleId = useId();

  // Runs after useDialogSync's effect, so after showModal() has set its own focus.
  useEffect(() => {
    const body = bodyRef.current;
    if (!open || !body) return;
    (
      body.querySelector<HTMLElement>("[data-autofocus]") ??
      body.querySelector<HTMLElement>(FIELD)
    )?.focus();
  }, [open]);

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
          <div ref={bodyRef} className="min-h-0 overflow-y-auto px-6 py-1">
            {children}
          </div>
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

/**
 * A dialog's form: Enter submits it unless it cannot save or is saving. Its failure
 * shows above Cancel and the submit button.
 */
export function DialogForm({
  onSubmit,
  canSave = true,
  mutation,
  errorFallback = "",
  submitLabel,
  tone = "primary",
  onCancel,
  children,
}: {
  onSubmit: () => void;
  canSave?: boolean;
  mutation?: { isPending: boolean; error: unknown };
  errorFallback?: string;
  submitLabel: string;
  tone?: "primary" | "destructive";
  onCancel: () => void;
  children: ReactNode;
}) {
  function submit(e: FormEvent) {
    e.preventDefault();
    if (canSave && !mutation?.isPending) onSubmit();
  }
  return (
    <form onSubmit={submit} className="space-y-4">
      {children}
      <FormError error={mutation?.error} fallback={errorFallback} />
      <DialogActions>
        <Button variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
        <Button
          type="submit"
          variant={tone}
          disabled={!canSave}
          loading={mutation?.isPending}
        >
          {submitLabel}
        </Button>
      </DialogActions>
    </form>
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
  errorFallback,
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
      <DialogForm
        onSubmit={onConfirm}
        mutation={mutation}
        errorFallback={errorFallback}
        submitLabel={confirmLabel}
        tone={tone}
        onCancel={cancel}
      >
        <p className="text-sm text-muted-foreground">{children}</p>
      </DialogForm>
    </Dialog>
  );
}
