import { type ReactNode, useRef } from "react";
import type { CellOut, PickerOut, RecordResponse } from "@/api/generated/model";
import { MenuItem } from "@/components/MenuItem";
import { ResponsivePopover } from "@/components/ResponsivePopover";
import { useUndoToast } from "@/components/UndoToast";
import { useIsMobile } from "@/hooks/useIsMobile";
import { cn } from "@/lib/cn";
import { formatDay } from "@/lib/format";
import { W } from "@/lib/home-words";
import { INSET_FOCUS } from "@/lib/input-styles";
import {
  type Edit,
  type RecordRef,
  useRecordWrite,
} from "../record/useRecordWrite";
import { DateBody } from "./DateBody";
import { PickerSearch } from "./PickerSearch";
import { TextEditor } from "./TextEditor";

/**
 * Where a cell renders: one line in a table row; a wrapping value in a record's field;
 * or a fact, a field in a page's row of them.
 */
export type CellFrame = "table" | "field" | "fact";

/** The room around a value, taken back by its box's margins, so its words stay put. */
const PAD: Record<CellFrame, string> = {
  table: "px-2",
  field: "px-1.5 py-1 max-md:py-2.5",
  // On the phone the status alone is a fact, a 44 px target.
  fact: "px-1 py-1 max-md:py-[13px]",
};
/** A value's box: the whole cell in a table, a field's lines, or a fact's one line. */
const BOX: Record<CellFrame, string> = {
  table: cn(PAD.table, "-mx-2 h-full"),
  field: cn(PAD.field, "-mx-1.5 -my-1 rounded-sm max-md:my-0 max-md:min-h-11"),
  fact: cn(
    PAD.fact,
    "-mx-1 -my-1 rounded-sm whitespace-nowrap max-md:-my-[13px]",
  ),
};
/** The box under a layer's button, ringed on hover and while the layer is open. */
const VALUE =
  "relative flex items-center hover:bg-card hover:shadow-[inset_0_0_0_1px_var(--border)] has-[[aria-expanded=true]]:bg-card has-[[aria-expanded=true]]:shadow-[inset_0_0_0_2px_var(--ring)]";

interface EditorProps {
  /** The record the cell is of. */
  record: RecordRef;
  cell: CellOut;
  picker: PickerOut;
  /** The label of the cell's column or field. */
  label: string;
  frame: CellFrame;
  /** The cell's full words, where they may be cut. */
  words?: string;
  /** The cell's markup. */
  children: ReactNode;
}

/** The one switch on how a cell is edited, for every frame. */
export function Editor(props: EditorProps) {
  if (props.picker.kind !== "text") return <LayerEditor {...props} />;
  const { record, cell, picker, label, frame, children } = props;
  return (
    <TextEditor
      record={record}
      picker={picker}
      label={label}
      value={String(cell.value ?? "")}
      oneLine={frame !== "field"}
      className={cn(
        BOX[frame],
        // The row's height is the line's, so the words and the field share one.
        frame === "table"
          ? "leading-(--row-line)"
          : "max-md:flex max-md:items-center",
      )}
      // A table's plain words are muted, and stay so as they are typed.
      fieldClassName={cn(
        PAD[frame],
        frame === "table" && "text-muted-foreground",
      )}
    >
      {children}
    </TextEditor>
  );
}

/**
 * A value whose editor opens in a layer: a menu, a list to search, or a date. Its button
 * lies over the value's whole box; a link in the value lies over the button.
 */
function LayerEditor({
  record,
  cell,
  picker,
  label,
  frame,
  words,
  children,
}: EditorProps) {
  const write = useRecordWrite();
  const say = useUndoToast();
  const phone = useIsMobile();
  const saving = write.saving(record.id, picker);
  const value = cell.value == null ? null : String(cell.value);
  const { kind, choices = [], pickers_key: list, omits = [] } = picker;
  /** Escape closed the layer, so its date is neither saved nor spoken of. */
  const cancelled = useRef(false);
  const calendar = useRef<HTMLDivElement>(null);

  const save = (edit: Edit) => void write.save(record, picker, edit);
  const pick = (choice: { value: string | null; label: string }) => {
    if (choice.value === value) return;
    save({
      value: choice.value,
      from: value,
      said: W["toast.value"](record.title, choice.label),
    });
  };
  return (
    <div className={cn(VALUE, BOX[frame])}>
      <span
        className={cn(
          "min-w-0 flex-1 [&_a]:relative [&_a]:z-[1]",
          frame !== "table" && "flex items-center",
          // A link, however long, leaves the end of the box to the editor.
          frame !== "table" && cell.link && "md:pr-6",
          saving && "opacity-60",
        )}
      >
        {children}
      </span>
      <ResponsivePopover
        role={kind === "choice" ? "menu" : "dialog"}
        // A date's first part has the label.
        title={kind === "date" ? undefined : label}
        triggerLabel={W["edit.name"](label, record.title)}
        triggerTitle={words}
        triggerClassName={cn(
          "size-full cursor-pointer rounded-[inherit]",
          INSET_FOCUS,
        )}
        className="absolute inset-0 rounded-[inherit]"
        busy={saving}
        popoverClassName={
          kind === "choice" ? undefined : kind === "search" ? "w-72 p-1" : ""
        }
        // On the phone a date's layer opens with no keyboard over its month.
        initialFocus={kind === "date" && phone ? calendar : undefined}
        onClose={(escaped) => {
          cancelled.current = escaped;
        }}
        trigger={null}
      >
        {(close) => {
          if (kind === "choice") {
            return choices.map((choice) => (
              <MenuItem
                key={choice.value}
                checked={choice.value === value}
                onSelect={() => pick(choice)}
              >
                {choice.label}
              </MenuItem>
            ));
          }
          if (kind === "search") {
            return (
              <PickerSearch
                choices={(pickers) => [
                  ...choices,
                  ...(list ? pickers[list] : []).filter(
                    (c) => !omits.includes(c.value),
                  ),
                ]}
                value={value}
                onPick={(choice) => {
                  close();
                  pick(choice);
                }}
              />
            );
          }
          return (
            <div ref={calendar} tabIndex={-1} className="outline-none">
              <DateBody
                label={label}
                value={value}
                picker={picker}
                cancelled={cancelled}
                close={close}
                onUnfinished={(why) =>
                  say(W["toast.refused"](record.title, why))
                }
                onSave={(answer) =>
                  save({
                    ...answer,
                    said: answer.value
                      ? W["toast.value"](record.title, formatDay(answer.value))
                      : W["toast.cleared"](record.title, label),
                  })
                }
              />
            </div>
          );
        }}
      </ResponsivePopover>
    </div>
  );
}

/**
 * A record's title, edited in its header alone: the heading `children` keeps its text,
 * and the field over it is as `className` types it. One with no picker is its heading.
 */
export function TitleEditor({
  record,
  className,
  children,
}: {
  record: Pick<RecordResponse, "id" | "title" | "title_picker">;
  className: string;
  children: ReactNode;
}) {
  if (!record.title_picker) return children;
  return (
    <TextEditor
      record={record}
      picker={record.title_picker}
      label={W["form.title"]}
      value={record.title}
      name={W["record.rename_name"](record.title)}
      said={W["toast.renamed"]}
      className={cn("-mx-1.5 -my-0.5 rounded-md px-1.5 py-0.5", className)}
      fieldClassName="px-1.5 py-0.5"
    >
      {children}
    </TextEditor>
  );
}
