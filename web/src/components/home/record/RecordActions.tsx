import { Ellipsis, Loader2 } from "lucide-react";
import { type ReactNode, useState } from "react";
import type { ActionOut, RecordResponse } from "@/api/generated/model";
import { Button, buttonClass } from "@/components/Button";
import { Dialog } from "@/components/Dialog";
import { MenuItem } from "@/components/MenuItem";
import { ResponsivePopover } from "@/components/ResponsivePopover";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import { RecordDialog } from "./RecordDialog";
import {
  isStatusAction,
  type StatusAction,
  useRecordWrite,
} from "./useRecordWrite";

/** The keys shown as actions; any other key the server sends is left out. */
const SHOWN = new Set<string>([
  "yes",
  "no",
  "reopen",
  "chased",
  "choose",
  "confirm",
  "reopen_choice",
  "change",
  "dates",
  "links",
  "add_step",
  "add_decision",
  "add_option",
  "add_task",
  "add_place",
]);

/**
 * A button's words while its write is sent: a spinner over them, at their size. The
 * button takes `relative` and `aria-busy`; it stays enabled, so it keeps focus.
 */
export function BusyLabel({
  busy,
  children,
}: {
  busy: boolean;
  children: ReactNode;
}) {
  return (
    <>
      {busy && (
        <Loader2
          aria-hidden
          className="absolute inset-0 m-auto size-4 animate-spin"
        />
      )}
      <span className={cn(busy && "invisible")}>{children}</span>
    </>
  );
}

/**
 * A button that writes its action's status on the item `id` at once. While the write
 * is sent, a spinner covers its hidden label, so its width does not change.
 */
export function StatusButton({
  action,
  id,
  title,
  variant,
  label,
  className,
}: {
  action: StatusAction;
  id: string;
  /** The item's title, for the toast. */
  title: string;
  variant: "primary" | "secondary";
  /** The accessible name, where the label alone does not name the item. */
  label?: string;
  className?: string;
}) {
  const write = useRecordWrite();
  const busy = write.busy(id, action);
  return (
    <Button
      size="compact"
      variant={variant}
      className={cn("relative", className)}
      aria-label={label}
      // Not disabled while it is sent: a disabled button drops focus.
      aria-busy={busy || undefined}
      onClick={() => void write.run({ action, id, title })}
    >
      <BusyLabel busy={busy}>{action.label}</BusyLabel>
    </Button>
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
  const actions = record.actions.filter((a) => SHOWN.has(a.key));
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
    isStatusAction(record.toggle)
      ? record.toggle
      : null;
  if (!done && pair.length === 0 && more.length === 0) return null;

  const choose = (action: ActionOut) => {
    if (isStatusAction(action)) {
      void write.run({ action, id: record.id, title: record.title });
    } else {
      setOpen(action);
    }
  };
  const needsPick = (action: ActionOut) =>
    action.key === "choose" && record.options.length > 0 && picked.length === 0;

  const buttons = pair.map((action) => {
    const variant = !done && action === pair[0] ? "primary" : "secondary";
    return isStatusAction(action) ? (
      <StatusButton
        key={action.key}
        action={action}
        id={record.id}
        title={record.title}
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
        <StatusButton
          action={done}
          id={record.id}
          title={record.title}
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
