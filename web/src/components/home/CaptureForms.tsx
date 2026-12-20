import { useState } from "react";
import { useDismissCapture, useFileCapture } from "@/api/generated/home/home";
import type { ChoiceOut } from "@/api/generated/model";
import { DialogForm } from "@/components/Dialog";
import { Select, TextField } from "@/components/form";
import { useUndoToast } from "@/components/UndoToast";
import { useHomePickers } from "@/hooks/useHomePickers";
import { W } from "@/lib/home-words";
import { useSaved } from "@/lib/query-keys";

/** The longest title an item takes. */
const TITLE_MAX = 300;

/** A capture as its forms take it: its id and its full words. */
type Capture = { id: string; text: string };

/** Saves, closes the dialog, and says what happened to the capture. */
function useHandled(
  capture: Capture,
  words: (text: string) => string,
  onDone: () => void,
) {
  const toast = useUndoToast();
  return useSaved("home", () => {
    onDone();
    toast(words(capture.text));
  });
}

/** One option per choice of a read. */
export function Choices({
  choices,
}: {
  choices: Pick<ChoiceOut, "value" | "label">[];
}) {
  return choices.map((c) => (
    <option key={c.value} value={c.value ?? ""}>
      {c.label}
    </option>
  ));
}

/** Files a capture as a new task in a project, or onto an open item. */
export function FileForm({
  capture,
  onDone,
}: {
  capture: Capture;
  onDone: () => void;
}) {
  const pickers = useHomePickers();
  // "" files the capture as a new task; an item's id files it onto that item.
  const [onto, setOnto] = useState("");
  const [title, setTitle] = useState(capture.text.trim().slice(0, TITLE_MAX));
  const [projectId, setProjectId] = useState("");
  const file = useFileCapture(useHandled(capture, W["toast.filed"], onDone));
  return (
    <DialogForm
      onSubmit={() =>
        file.mutate({
          captureId: capture.id,
          data: onto
            ? { item_id: onto }
            : { type: "task", title: title.trim(), parent_id: projectId },
        })
      }
      canSave={onto !== "" || (title.trim() !== "" && projectId !== "")}
      mutation={file}
      errorFallback={W["dialog.error"]}
      submitLabel={W["dialog.file"]}
      onCancel={onDone}
    >
      <p className="text-sm text-muted-foreground">{capture.text}</p>
      <Select label={W["file.as"]} value={onto} onChange={setOnto}>
        <option value="">{W["file.new_task"]}</option>
        <optgroup label={W["file.existing"]}>
          <Choices choices={pickers.data?.items ?? []} />
        </optgroup>
      </Select>
      {onto === "" && (
        <>
          <TextField
            label={W["form.title"]}
            value={title}
            onChange={setTitle}
          />
          <Select
            label={W["file.project"]}
            value={projectId}
            onChange={setProjectId}
          >
            <option value="">{W["form.choose"]}</option>
            <Choices choices={pickers.data?.projects ?? []} />
          </Select>
        </>
      )}
    </DialogForm>
  );
}

/** Dismisses a capture, with the reason. */
export function DismissForm({
  capture,
  onDone,
}: {
  capture: Capture;
  onDone: () => void;
}) {
  const [reason, setReason] = useState("");
  const dismiss = useDismissCapture(
    useHandled(capture, W["toast.dismissed"], onDone),
  );
  return (
    <DialogForm
      onSubmit={() =>
        dismiss.mutate({
          captureId: capture.id,
          data: { reason: reason.trim() },
        })
      }
      canSave={reason.trim() !== ""}
      mutation={dismiss}
      errorFallback={W["dialog.error"]}
      submitLabel={W["dialog.dismiss"]}
      onCancel={onDone}
    >
      <p className="text-sm text-muted-foreground">{capture.text}</p>
      <TextField
        label={W["dismiss.reason"]}
        value={reason}
        onChange={setReason}
      />
    </DialogForm>
  );
}
