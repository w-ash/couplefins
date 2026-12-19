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

/** Keys this release shows; any other key the server sends is left out. */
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
}: {
  action: StatusAction;
  id: string;
  /** The item's title, for the toast. */
  title: string;
  variant: "primary" | "secondary";
  /** The accessible name, where the label alone does not name the item. */
  label?: string;
}) {
  const write = useRecordWrite();
  const busy = write.busy(id, action);
  return (
    <Button
      size="compact"
      variant={variant}
      className="relative"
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
 * `choose` needs before it can run.
 */
export function RecordActions({
  record,
  picked,
}: {
  record: RecordResponse;
  picked: string[];
}) {
  const [open, setOpen] = useState<ActionOut | null>(null);
  const write = useRecordWrite();
  const actions = record.actions.filter((a) => SHOWN.has(a.key));
  const primary = actions.find((a) => a.primary);
  const pair =
    primary?.key === "yes" || primary?.key === "no"
      ? actions.filter((a) => a.key === "yes" || a.key === "no")
      : primary
        ? [primary]
        : [];
  const more = actions.filter((a) => !pair.includes(a));
  if (actions.length === 0) return null;

  const choose = (action: ActionOut) => {
    if (isStatusAction(action)) {
      void write.run({ action, id: record.id, title: record.title });
    } else {
      setOpen(action);
    }
  };
  const needsPick = (action: ActionOut) =>
    action.key === "choose" && record.options.length > 0 && picked.length === 0;

  return (
    <div className="flex flex-wrap items-center gap-2">
      {pair.map((action) => {
        const variant = action === pair[0] ? "primary" : "secondary";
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
      })}
      {more.length > 0 && (
        <ResponsivePopover
          role="menu"
          title={W["record.more_name"](record.title)}
          triggerLabel={W["record.more_name"](record.title)}
          triggerClassName={cn(
            buttonClass({ variant: "secondary", size: "compact" }),
            "aria-expanded:bg-muted",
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
