import { Ellipsis, Loader2 } from "lucide-react";
import { type ComponentProps, useState } from "react";
import type { ActionOut, RecordResponse } from "@/api/generated/model";
import { Button, buttonClass } from "@/components/Button";
import { Dialog } from "@/components/Dialog";
import { MenuItem } from "@/components/MenuItem";
import { ResponsivePopover } from "@/components/ResponsivePopover";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import { RecordDialog } from "./RecordDialog";
import {
  isWriteAction,
  type RecordRef,
  useRecordWrite,
  type WriteAction,
} from "./useRecordWrite";

/**
 * A button that writes at once. While its write is sent a spinner covers its hidden
 * words, so its width does not change, and it stays enabled, so it keeps focus.
 */
export function BusyButton({
  busy,
  className,
  children,
  ...button
}: Omit<ComponentProps<typeof Button>, "size"> & { busy: boolean }) {
  return (
    <Button
      {...button}
      size="compact"
      className={cn("relative", className)}
      aria-busy={busy || undefined}
    >
      {busy && (
        <Loader2
          aria-hidden
          className="absolute inset-0 m-auto size-4 animate-spin"
        />
      )}
      <span className={cn(busy && "invisible")}>{children}</span>
    </Button>
  );
}

/** A button that writes its action's values on `record` at once. */
export function WriteButton({
  action,
  record,
  variant,
  label,
  className,
}: {
  action: WriteAction;
  record: RecordRef;
  variant: "primary" | "secondary";
  /** The accessible name, where the label alone does not name the item. */
  label?: string;
  className?: string;
}) {
  const write = useRecordWrite();
  return (
    <BusyButton
      busy={write.busy(record.id, action)}
      variant={variant}
      className={className}
      aria-label={label}
      onClick={() => void write.act(action, record)}
    >
      {action.label}
    </BusyButton>
  );
}

/**
 * The record's one action button (a proposal's Yes and No as one pair), then More with
 * the rest, in the server's order. `picked` are a decision's chosen options, which
 * `choose` needs before it can run. On the phone the buttons fill the width in two
 * `part`s: the lead (a task's Done first, labelled by its toggle, and the action then
 * secondary), and More.
 */
export function RecordActions({
  record,
  picked,
  part,
}: {
  record: RecordResponse;
  picked: string[];
  part?: "lead" | "more";
}) {
  const [open, setOpen] = useState<ActionOut | null>(null);
  const write = useRecordWrite();
  const { actions } = record;
  const primary = actions.find((a) => a.primary);
  const lead =
    primary?.key === "yes" || primary?.key === "no"
      ? actions.filter((a) => a.key === "yes" || a.key === "no")
      : primary
        ? [primary]
        : [];
  const pair = part === "more" ? [] : lead;
  const more = part === "lead" ? [] : actions.filter((a) => !lead.includes(a));
  const done =
    part === "lead" &&
    record.type === "task" &&
    record.toggle &&
    isWriteAction(record.toggle)
      ? record.toggle
      : null;
  if (!done && pair.length === 0 && more.length === 0) return null;

  const choose = (action: ActionOut) => {
    if (isWriteAction(action)) {
      void write.act(action, record);
    } else {
      setOpen(action);
    }
  };
  const needsPick = (action: ActionOut) =>
    action.key === "choose" && record.options.length > 0 && picked.length === 0;

  const buttons = pair.map((action) => {
    const variant = !done && action === pair[0] ? "primary" : "secondary";
    return isWriteAction(action) ? (
      <WriteButton
        key={action.key}
        action={action}
        record={record}
        variant={variant}
      />
    ) : (
      <Button
        key={action.key}
        size="compact"
        variant={variant}
        disabled={needsPick(action)}
        onClick={() => choose(action)}
      >
        {action.label}
      </Button>
    );
  });
  return (
    <div
      className={
        part ? "flex flex-col gap-2" : "flex flex-wrap items-center gap-2"
      }
    >
      {done && (
        <WriteButton
          action={done}
          record={record}
          variant={record.done ? "secondary" : "primary"}
          className="min-h-12"
        />
      )}
      {part && buttons.length > 0 ? (
        <div className="flex gap-2 [&>*]:flex-1">{buttons}</div>
      ) : (
        buttons
      )}
      {more.length > 0 && (
        <ResponsivePopover
          role="menu"
          triggerLabel={W["record.more_name"](record.title)}
          triggerClassName={cn(
            buttonClass({ variant: "secondary", size: "compact" }),
            "aria-expanded:bg-muted",
            part && "w-full",
          )}
          trigger={
            <>
              <Ellipsis aria-hidden className="size-4" />
              {W["record.more"]}
            </>
          }
        >
          {() =>
            more.map((action) => (
              <MenuItem
                key={action.key}
                disabled={needsPick(action)}
                onSelect={() => choose(action)}
              >
                {action.label}
              </MenuItem>
            ))
          }
        </ResponsivePopover>
      )}
      <Dialog
        open={open !== null}
        onClose={() => setOpen(null)}
        title={open?.label ?? ""}
      >
        {open && (
          <RecordDialog
            record={record}
            action={open}
            picked={picked}
            onDone={() => setOpen(null)}
          />
        )}
      </Dialog>
    </div>
  );
}
