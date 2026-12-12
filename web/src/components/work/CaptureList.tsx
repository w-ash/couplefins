import { useId, useState } from "react";
import type {
  CaptureOut,
  FirstViewResponse,
  HandledCaptureOut,
  WorkItemResponse,
} from "@/api/generated/model";
import {
  useDismissCapture,
  useFileCapture,
  useUndoChange,
} from "@/api/generated/work/work";
import { Button } from "@/components/Button";
import { Dialog, DialogForm } from "@/components/Dialog";
import { DisclosureButton } from "@/components/ExpandChevron";
import { FormError, NamedOptions, Select, TextField } from "@/components/form";
import { InlineError } from "@/components/InlineError";
import { Section, SectionList } from "@/components/Section";
import { dotted, formatShortDate } from "@/lib/format";
import { useSaved } from "@/lib/query-keys";
import { isClosed, type TrackerIndex } from "@/lib/work";

/** The longest title an item takes. */
const TITLE_MAX = 300;

type Acting = { kind: "file" | "dismiss"; capture: CaptureOut } | null;

/**
 * Captures from the daily notice, each to file or dismiss: the reader's own, then the
 * other person's behind one line, then those one of them filed or dismissed for the
 * other, each with Undo. The server words the line and each note.
 */
export function CaptureList({
  view,
  index,
}: {
  view: Pick<
    FirstViewResponse,
    "captures" | "others_captures" | "handled_captures"
  >;
  index: TrackerIndex;
}) {
  const [acting, setActing] = useState<Acting>(null);
  const [othersOpen, setOthersOpen] = useState(false);
  const othersId = useId();
  const close = () => setActing(null);
  const { captures, others_captures: others, handled_captures: handled } = view;
  if (captures.length === 0 && !others && handled.length === 0) return null;
  const row = (capture: CaptureOut, whose?: string) => (
    <CaptureRow
      key={capture.id}
      capture={capture}
      whose={whose}
      onAct={(kind) => setActing({ kind, capture })}
    />
  );

  return (
    <Section
      id="work-captured"
      title="Captured"
      description="From the daily notice. File each as a task or onto an item, or dismiss it."
    >
      {captures.length > 0 && (
        <SectionList>{captures.map((c) => row(c))}</SectionList>
      )}
      {others && (
        <div className="mt-2">
          <DisclosureButton
            expanded={othersOpen}
            onToggle={() => setOthersOpen(!othersOpen)}
            controls={othersId}
          >
            {others.line}
          </DisclosureButton>
          {othersOpen && (
            <SectionList id={othersId}>
              {others.captures.map((c) => row(c, others.whose))}
            </SectionList>
          )}
        </div>
      )}
      {handled.length > 0 && <HandledList handled={handled} />}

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

/** One open capture with its actions; `whose` marks the other person's. */
function CaptureRow({
  capture,
  whose,
  onAct,
}: {
  capture: CaptureOut;
  whose?: string;
  onAct: (kind: "file" | "dismiss") => void;
}) {
  return (
    <li className="space-y-2 py-2.5">
      <div>
        <p className="whitespace-pre-line text-sm text-foreground">
          {capture.text}
        </p>
        <p className="text-xs text-muted-foreground">
          {dotted(whose, `Captured ${formatShortDate(capture.captured_at)}`)}
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant="secondary" onClick={() => onAct("file")}>
          File it
        </Button>
        <Button size="sm" variant="secondary" onClick={() => onAct("dismiss")}>
          Dismiss
        </Button>
      </div>
    </li>
  );
}

/** Captures one person filed or dismissed for the other; Undo opens one again. */
function HandledList({ handled }: { handled: HandledCaptureOut[] }) {
  const undo = useUndoChange(useSaved("work"));
  return (
    <SectionList className="mt-2 border-t border-border-muted">
      {handled.map((h) => (
        <li
          key={h.change_id}
          className="flex items-start justify-between gap-3 py-2.5"
        >
          <div className="min-w-0">
            <p className="whitespace-pre-line text-sm text-foreground">
              {h.text}
            </p>
            <p className="text-xs text-muted-foreground">{h.words}</p>
          </div>
          <Button
            size="sm"
            variant="secondary"
            disabled={undo.isPending}
            onClick={() => undo.mutate({ changeId: h.change_id })}
          >
            Undo
          </Button>
        </li>
      ))}
      {undo.isError && (
        <li className="py-2">
          <FormError error={undo.error} fallback="Could not undo it" />
        </li>
      )}
      {undo.data?.undone === false && (
        <li className="py-2">
          <InlineError>
            The item filed from it changed since, so nothing was undone.
          </InlineError>
        </li>
      )}
    </SectionList>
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
