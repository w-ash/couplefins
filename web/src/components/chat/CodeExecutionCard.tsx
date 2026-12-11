import { Check, Loader2, SquareTerminal } from "lucide-react";
import { useState } from "react";
import { DisclosureButton } from "@/components/ExpandChevron";
import type { CodeExecution } from "@/lib/chat";
import { cn } from "@/lib/cn";

/** A block of code or output inside a chat message. */
export const monoBlockClass =
  "overflow-x-auto rounded-lg bg-background p-3 font-mono text-xs leading-normal";

/** A card under a chat message: a run of code, or an action to confirm. */
export const chatCardClass =
  "rounded-lg border border-border bg-card px-4 py-3";

function statusLabel(execution: CodeExecution): string {
  if (execution.returnCode === undefined) return "Running code…";
  if (execution.returnCode !== 0)
    return `Code failed (exit ${execution.returnCode})`;
  return "Ran code";
}

export function CodeExecutionCard({ execution }: { execution: CodeExecution }) {
  const [expanded, setExpanded] = useState(false);
  const isRunning = execution.returnCode === undefined;
  const failed = !isRunning && execution.returnCode !== 0;
  const hasOutput = Boolean(execution.stdout || execution.stderr);

  return (
    <div className={chatCardClass}>
      <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
        <SquareTerminal className="size-3.5" />
        {isRunning ? (
          <Loader2 className="size-3 animate-spin" />
        ) : (
          <Check className="size-3" />
        )}
        <span className={cn(failed && "text-destructive-muted-foreground")}>
          {statusLabel(execution)}
        </span>
      </div>
      <pre className={cn(monoBlockClass, "mt-2 max-h-48")}>
        {execution.command}
      </pre>
      {hasOutput && (
        <DisclosureButton
          expanded={expanded}
          onToggle={() => setExpanded((e) => !e)}
          size="xs"
          className="mt-2"
        >
          {expanded ? "Hide output" : "Show output"}
        </DisclosureButton>
      )}
      {expanded && hasOutput && (
        <div className="mt-2 flex flex-col gap-2">
          {execution.stdout && (
            <pre className={monoBlockClass}>{execution.stdout}</pre>
          )}
          {execution.stderr && (
            <pre
              className={cn(
                monoBlockClass,
                "text-destructive-muted-foreground",
              )}
            >
              {execution.stderr}
            </pre>
          )}
        </div>
      )}
    </div>
  );
}
