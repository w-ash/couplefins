import { useState } from "react";
import type { CaptureOut, WorkItemResponse } from "@/api/generated/model";
import { useDismissCapture, useFileCapture } from "@/api/generated/work/work";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { ResponsiveDialog } from "@/components/ResponsiveDialog";
import { SectionHeader } from "@/components/SectionHeader";
import { formatShortDate } from "@/lib/format";
import { useSaved } from "@/lib/query-keys";
import { isClosed } from "@/lib/work-visuals";
import {
  FormActions,
  NamedOptions,
  RefusalError,
  Select,
  TextField,
} from "./fields";

/** The longest title an item takes. */
const TITLE_MAX = 300;

type Acting = { kind: "file" | "dismiss"; capture: CaptureOut } | null;

/** The reader's captures from the daily notice, each to file as a task or dismiss. */
export function CaptureList({
  captures,
  projects,
}: {
  captures: CaptureOut[];
  projects: WorkItemResponse[];
}) {
  const [acting, setActing] = useState<Acting>(null);
  const close = () => setActing(null);
  if (captures.length === 0) return null;

  return (
    <Card as="section" aria-labelledby="work-captured">
      <SectionHeader id="work-captured" title="Captured" />
      <p className="text-xs text-muted-foreground">
        From your daily notice. File each as a task or dismiss it.
      </p>
      <ul className="mt-1 divide-y divide-border-muted">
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
                File as a task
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
      </ul>

      <ResponsiveDialog
        open={acting?.kind === "file"}
        onClose={close}
        title="File as a task"
      >
        {acting?.kind === "file" && (
          <FileForm
            capture={acting.capture}
            projects={projects}
            onDone={close}
          />
        )}
      </ResponsiveDialog>
      <ResponsiveDialog
        open={acting?.kind === "dismiss"}
        onClose={close}
        title="Dismiss the capture"
      >
        {acting?.kind === "dismiss" && (
          <DismissForm capture={acting.capture} onDone={close} />
        )}
      </ResponsiveDialog>
    </Card>
  );
}

function FileForm({
  capture,
  projects,
  onDone,
}: {
  capture: CaptureOut;
  projects: WorkItemResponse[];
  onDone: () => void;
}) {
  const [title, setTitle] = useState(capture.text.trim().slice(0, TITLE_MAX));
  const [projectId, setProjectId] = useState("");
  const file = useFileCapture(useSaved("work", onDone));
  const open = projects
    .filter((p) => !isClosed(p))
    .map((p) => ({ id: p.id, name: p.title }));
  const canSave = title.trim() !== "" && projectId !== "";

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!canSave || file.isPending) return;
    file.mutate({
      captureId: capture.id,
      data: { type: "task", title: title.trim(), parent_id: projectId },
    });
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <TextField label="Title" value={title} onChange={setTitle} />
      <Select label="Project" value={projectId} onChange={setProjectId}>
        <option value="">Choose a project</option>
        <NamedOptions records={open} />
      </Select>
      <RefusalError error={file.error} fallback="Could not file the capture" />
      <FormActions onCancel={onDone} canSave={canSave} pending={file.isPending}>
        File the task
      </FormActions>
    </form>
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
  const canSave = reason.trim() !== "";

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!canSave || dismiss.isPending) return;
    dismiss.mutate({
      captureId: capture.id,
      data: { reason: reason.trim() },
    });
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <p className="text-sm text-muted-foreground">{capture.text}</p>
      <TextField
        label="Reason (needed)"
        value={reason}
        onChange={setReason}
        placeholder="Already done, or not needed"
      />
      <RefusalError
        error={dismiss.error}
        fallback="Could not dismiss the capture"
      />
      <FormActions
        onCancel={onDone}
        canSave={canSave}
        pending={dismiss.isPending}
      >
        Dismiss the capture
      </FormActions>
    </form>
  );
}
