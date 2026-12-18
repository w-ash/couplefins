import { Check } from "lucide-react";
import type { ReactNode } from "react";
import { usePopover } from "@/components/ResponsivePopover";
import { cn } from "@/lib/cn";

/** Whether focus is in a text field in the same popover as `item`, which a mouse must not take away. */
function typingNearby(item: HTMLElement): boolean {
  const active = document.activeElement;
  const typing =
    active instanceof HTMLTextAreaElement ||
    (active instanceof HTMLInputElement &&
      !["checkbox", "radio", "button", "submit", "reset"].includes(
        active.type,
      )) ||
    (active instanceof HTMLElement && active.isContentEditable);
  return (
    typing &&
    !!item
      .closest('[role="menu"], [role="dialog"], [role="listbox"]')
      ?.contains(active)
  );
}

/**
 * One choice in a `ResponsivePopover` menu. Choosing it closes the menu, then runs
 * `onSelect`. A mouse moves focus, so one highlight follows pointer and keyboard, and
 * leaving the item leaves none highlighted.
 * A radio item shows a check in its 16 px slot while `checked`. A disabled item keeps
 * focus and says why in `description`.
 */
export function MenuItem({
  children,
  onSelect,
  checked,
  disabled = false,
  description,
  detail,
}: {
  children: ReactNode;
  onSelect: () => void;
  /** Makes the item a `menuitemradio`, checked or not. */
  checked?: boolean;
  disabled?: boolean;
  /** A line under the label, as a disabled item's reason. */
  description?: ReactNode;
  /** Words or a `Kbd` at the item's end. */
  detail?: ReactNode;
}) {
  const popover = usePopover();
  const radio = checked !== undefined;
  return (
    // biome-ignore lint/a11y/useAriaPropsSupportedByRole: aria-checked is set only with the menuitemradio role.
    <button
      type="button"
      role={radio ? "menuitemradio" : "menuitem"}
      aria-checked={radio ? checked : undefined}
      aria-disabled={disabled || undefined}
      tabIndex={-1}
      onPointerMove={(e) => {
        if (e.pointerType === "mouse" && !typingNearby(e.currentTarget)) {
          e.currentTarget.focus({ preventScroll: true });
        }
      }}
      onPointerLeave={(e) => {
        if (document.activeElement === e.currentTarget) popover?.release();
      }}
      onClick={() => {
        if (disabled) return;
        popover?.close();
        onSelect();
      }}
      className={cn(
        "flex min-h-11 w-full items-center gap-2 rounded-md px-2 py-1 text-left text-sm focus:bg-muted focus-visible:-outline-offset-2 md:min-h-8",
        // A menu with radio items keeps every label on the column after the check slot.
        !radio && "in-[[role=menu]:has([role=menuitemradio])]:pl-8",
        disabled
          ? "cursor-not-allowed text-muted-foreground"
          : "text-popover-foreground focus:text-foreground",
      )}
    >
      {radio && (
        <span aria-hidden className="flex size-4 shrink-0 items-center">
          {checked && <Check className="size-4" />}
        </span>
      )}
      <span className="flex min-w-0 flex-1 flex-col">
        <span
          className="truncate"
          title={typeof children === "string" ? children : undefined}
        >
          {children}
        </span>
        {description && (
          <span className="text-xs text-muted-foreground">{description}</span>
        )}
      </span>
      {detail && (
        <span className="shrink-0 text-xs text-muted-foreground">{detail}</span>
      )}
    </button>
  );
}

/** A heading over a group of menu items. */
export function MenuLabel({ children }: { children: ReactNode }) {
  return (
    <div
      role="presentation"
      className="px-2 pt-2 pb-1 text-xs font-medium text-muted-foreground"
    >
      {children}
    </div>
  );
}

/** A line between groups of menu items. */
export function MenuSeparator() {
  return <hr className="my-1 border-border-muted" />;
}
