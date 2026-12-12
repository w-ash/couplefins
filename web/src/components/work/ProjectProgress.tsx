import type { FirstViewProject } from "@/api/generated/model";
import { ProgressBar } from "@/components/ProgressBar";
import { StaleNote } from "./StaleNote";

/**
 * A project's status and forecast in the server's words, a bar of its tasks done once
 * one is done, and its flags.
 */
export function ProjectProgress({ project }: { project: FirstViewProject }) {
  const pct = project.total ? (project.done / project.total) * 100 : 0;
  return (
    <>
      {project.meta && (
        <p className="text-sm text-muted-foreground">{project.meta}</p>
      )}
      {project.progress && (
        <div className="flex items-center gap-3">
          <div className="w-24 sm:w-40">
            <ProgressBar pct={pct} />
          </div>
          <span className="text-xs tabular-nums text-muted-foreground">
            {project.progress}
          </span>
        </div>
      )}
      <StaleNote text={project.flag} />
    </>
  );
}
