import { draggable } from "@atlaskit/pragmatic-drag-and-drop/adapter/element-adapter";
import { setCustomNativeDragPreview } from "@atlaskit/pragmatic-drag-and-drop/utils/set-custom-native-drag-preview";
import { GripVertical } from "lucide-react";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";
import type { RowOut } from "@/api/generated/model";
import { Combobox } from "@/components/Combobox";
import { IconButton } from "@/components/IconButton";
import { IS_MAC, Kbd } from "@/components/Kbd";
import { MenuItem } from "@/components/MenuItem";
import { NotLoaded } from "@/components/PageStates";
import { ResponsivePopover } from "@/components/ResponsivePopover";
import { useHomePickers } from "@/hooks/useHomePickers";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import { INSET_FOCUS } from "@/lib/input-styles";
import { rowTitle, useCellActions } from "./cells";
import { type Move, moveInto, rowMoves, sameGroup } from "./reorder";

/**
 * The menu that moves a row: Move up and Move down, each over the line that says where
 * it lands, then Move to…, which shows every other group in the menu's place. With
 * `touch`, the phone's sheet under the row's title: it has no Move to…, and leaves out a
 * move the row cannot make, which the menu shows off.
 */
export function MoveMenu({
  row,
  touch = false,
  trigger,
  triggerClassName,
  tooltip,
}: {
  row: RowOut;
  touch?: boolean;
  trigger: ReactNode;
  triggerClassName: string;
  tooltip?: ReactNode;
}) {
  const mover = useCellActions()?.mover;
  const title = rowTitle(row);
  const [placing, setPlacing] = useState(false);
  return (
    <ResponsivePopover
      role={placing ? "dialog" : "menu"}
      popoverClassName={placing ? "w-72 p-1" : undefined}
      onClose={() => setPlacing(false)}
      title={placing ? W["picker.name"](title) : touch ? title : undefined}
      triggerLabel={W["move.grip_name"](title)}
      triggerClassName={triggerClassName}
      tooltip={tooltip}
      trigger={trigger}
    >
      {(close) => {
        const found = mover?.find(row.id);
        if (!mover || !found) return null;
        const { make } = mover;
        if (placing) {
          return (
            <Placements
              row={row}
              onMove={(move) => {
                close();
                make(row, move, "menu");
              }}
            />
          );
        }
        const moves = rowMoves(row, found.list);
        return (
          <>
            {(["up", "down"] as const).map((way) => {
              const { line, move } = moves[way];
              if (touch && !move) return null;
              return (
                <MenuItem
                  key={way}
                  disabled={!move}
                  onSelect={() => move && make(row, move, "menu")}
                >
                  <span className="flex items-center justify-between gap-3">
                    {W[`move.${way}`]}
                    {!touch && <Kbd>{W[`move.${way}_key`](IS_MAC)}</Kbd>}
                  </span>
                  <span className="block truncate text-xs text-muted-foreground">
                    {line}
                  </span>
                </MenuItem>
              );
            })}
            {!touch && (
              <MenuItem keepOpen onSelect={() => setPlacing(true)}>
                {W["move.to"]}
              </MenuItem>
            )}
          </>
        );
      }}
    </ResponsivePopover>
  );
}

/** The groups "Move to…" offers a row: those of its kind but its own. */
function Placements({
  row,
  onMove,
}: {
  row: RowOut;
  onMove: (move: Move) => void;
}) {
  const pickers = useHomePickers();
  if (pickers.error && !pickers.data) {
    return (
      <NotLoaded
        inline
        error={pickers.error}
        onRetry={() => void pickers.refetch()}
      />
    );
  }
  const own = row.reorder_group;
  const choices = pickers.data?.placements.filter(
    (p) => own?.kind === p.group.kind && !sameGroup(p.group, own),
  );
  if (choices?.length === 0) {
    return (
      <p className="px-3 py-2 text-sm text-muted-foreground">
        {W["picker.none"]}
      </p>
    );
  }
  // Drawn before the choices load, so focus goes to it.
  return (
    <Combobox
      mode="single"
      inline
      allowCreate={false}
      placeholder={W["search.placeholder"]}
      options={(choices ?? []).map((p) => ({
        value: p.value,
        label: p.label,
        group: p.detail ?? undefined,
      }))}
      value=""
      onChange={(value) => {
        const to = choices?.find((p) => p.value === value);
        if (to) onMove(moveInto(to.group, to.value, to.label));
      }}
    />
  );
}

/** What a row looks like under the pointer while it is dragged. */
function DragChip({ title }: { title: string }) {
  return (
    <div className="flex h-9 w-max max-w-70 items-center gap-2 rounded-lg border border-border bg-card px-2 text-sm text-foreground">
      <GripVertical
        aria-hidden
        className="size-4 shrink-0 text-muted-foreground"
      />
      <span className="truncate font-semibold">{title}</span>
    </div>
  );
}

/** A grip's box, in the pane's margin beside its row; it shows with the row's hover or focus. */
const GRIP_BOX =
  "absolute inset-y-0 right-full flex w-6 items-center opacity-0 group-focus-within/row:opacity-100 group-hover/row:opacity-100";

/** A row's grip: a drag of it moves the row, and a press opens its Move menu. */
export function Grip({ row }: { row: RowOut }) {
  const box = useRef<HTMLSpanElement>(null);
  const title = rowTitle(row);
  useEffect(() => {
    const element = box.current;
    if (!element) return;
    return draggable({
      element,
      getInitialData: () => ({ rowId: row.id }),
      onGenerateDragPreview: ({ nativeSetDragImage }) =>
        setCustomNativeDragPreview({
          nativeSetDragImage,
          // The pointer holds the chip by its grip.
          getOffset: () => ({ x: 16, y: 18 }),
          render: ({ container }) => {
            const root = createRoot(container);
            flushSync(() => root.render(<DragChip title={title} />));
            return () => root.unmount();
          },
        }),
    });
  }, [row.id, title]);
  return (
    <span ref={box} className={GRIP_BOX}>
      <MoveMenu
        row={row}
        trigger={<GripVertical aria-hidden className="size-4" />}
        triggerClassName={cn(
          "flex size-6 cursor-grab items-center justify-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground",
          INSET_FOCUS,
        )}
        tooltip={W["move.grip_tip"]}
      />
    </span>
  );
}

/** The grip of a row in a table that does not drag now; `why` is its tooltip. */
export function GripOff({ row, why }: { row: RowOut; why: string }) {
  return (
    <span className={GRIP_BOX}>
      <IconButton
        label={W["move.grip_name"](rowTitle(row))}
        tooltip={why}
        icon={GripVertical}
        aria-disabled
        tabIndex={-1}
        className="size-6! cursor-not-allowed opacity-50"
      />
    </span>
  );
}
