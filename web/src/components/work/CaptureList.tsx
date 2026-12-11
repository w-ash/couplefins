import { useState } from "react";
import type { CaptureOut, WorkItemResponse } from "@/api/generated/model";
import { useDismissCapture, useFileCapture } from "@/api/generated/work/work";
import { Button } from "@/components/Button";
import { Dialog, DialogForm } from "@/components/Dialog";
import { NamedOptions, Select, TextField } from "@/components/form";
import { Section, SectionList } from "@/components/Section";
import { formatShortDate } from "@/lib/format";
import { useSaved } from "@/lib/query-keys";
import { isClosed, type TrackerIndex } from "@/lib/work";

/** The longest title an item takes. */
const TITLE_MAX = 300;

type Acting = { kind: "file" | "dismiss"; capture: CaptureOut } | null;

/** The reader's captures from the daily notice, each to file or dismiss. */
export function CaptureList({
  captures,
  index,
}: {
  captures: CaptureOut[];
  index: TrackerIndex;
}) {
  const [acting, setActing] = useState<Acting>(null);
  const close = () => setActing(null);
  if (captures.length === 0) return null;

  return (
    <Section
      id="work-captured"
      title="Captured"
      description="From your daily notice. File each as a task or onto an item, or dismiss it."
    >
      <SectionList>
        {captures.map((capture) => (
          <li key={capture.id} className="space-y-2 py-2.5">
            <div>
              <p className="whitespace-pre-line text-sm text-foreground">
                {capture.text}
              </p>
              <p className="text-xs text-muted-foreground">
                Captured {formatShortDate(capture.captured_at)}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                variant="secondary"
                onClick={() => setActing({ kind: "file", capture })}
              >
                File it
              </Button>
              <Button
                size="sm"
                variant="secondary"
                onClick={() => setActing({ kind: "dismiss", capture })}
              >
                Dismiss
              </Button>
            </div>
          </li>
        ))}
      </SectionList>

      <Dialog
        open={acting !== null}
        onClose={close}
        title={
          acting?.kind === "dismiss"
            ? "Dismiss the capture"
            : "File the capture"
        }
      >
        {acting?.kind === "file" && (
          <FileForm capture={acting.capture} index={index} onDone={close} />
        )}
        {acting?.kind === "dismiss" && (
          <DismissForm capture={acting.capture} onDone={close} />
        )}
      </Dialog>
    </Section>
  );
}

function FileForm({
  capture,
  index,
  onDone,
}: {
  capture: CaptureOut;
  index: TrackerIndex;
  onDone: () => void;
}) {
  // "" files the capture as a new task; an item's id files it onto that item.
  const [onto, setOnto] = useState("");
  const [title, setTitle] = useState(capture.text.trim().slice(0, TITLE_MAX));
  const [projectId, setProjectId] = useState("");
  const file = useFileCapture(useSaved("work", onDone));
  const open = (items: WorkItemResponse[]) => items.filter((i) => !isClosed(i));
  const targets = open([...index.items.values()])
    .filter((i) => i.type !== "option")
    .sort((a, b) => a.title.localeCompare(b.title));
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
      errorFallback="Could not file the capture"
      submitLabel="File the capture"
      onCancel={onDone}
    >
      <p className="text-sm text-muted-foreground">{capture.text}</p>
      <Select label="File as" value={onto} onChange={setOnto}>
        <option value="">A new task</option>
        <optgroup label="Onto an existing item">
          <NamedOptions records={targets} />
        </optgroup>
      </Select>
      {onto === "" && (
        <>
          <TextField label="Title" value={title} onChange={setTitle} />
          <Select label="Project" value={projectId} onChange={setProjectId}>
            <option value="">Choose a project</option>
            <NamedOptions records={open(index.projects)} />
          </Select>
        </>
      )}
    </DialogForm>
  );
}

function DismissForm({
  capture,
  onDone,
}: {
  capture: CaptureOut;
  onDone: () => void;
}) {
  const [reason, setReason] = useState("");
  const dismiss = useDismissCapture(useSaved("work", onDone));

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
      errorFallback="Could not dismiss the capture"
      submitLabel="Dismiss the capture"
      onCancel={onDone}
    >
      <p className="text-sm text-muted-foreground">{capture.text}</p>
      <TextField
        label="Reason (needed)"
        value={reason}
        onChange={setReason}
        placeholder="Already done, or not needed"
      />
    </DialogForm>
  );
}
