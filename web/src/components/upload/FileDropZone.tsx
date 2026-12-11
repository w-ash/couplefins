import { FileText, UploadCloud } from "lucide-react";
import { type DragEvent, useEffect, useRef, useState } from "react";
import { Banner } from "@/components/Banner";
import { cn } from "@/lib/cn";
import { formatFileSize } from "@/lib/format";
import { textLinkClass } from "@/lib/input-styles";

/**
 * A file picker that also takes a dropped file. It refuses a file of the wrong
 * type, an empty file, or one over the size limit, and says why.
 */
export function FileDropZone({
  accept,
  onFile,
  disabled,
  currentFile,
  maxSizeBytes,
}: {
  accept: string;
  onFile: (file: File) => void;
  disabled: boolean;
  currentFile: File | null;
  maxSizeBytes: number;
}) {
  const [isDragOver, setIsDragOver] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Enter and leave fire for each child, so count them to know when the drag leaves.
  const dragDepth = useRef(0);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (currentFile === null) setError(null);
  }, [currentFile]);

  function take(file: File | undefined) {
    if (!file) return;
    const problem = !file.name.toLowerCase().endsWith(accept)
      ? `Only ${accept} files are accepted`
      : file.size === 0
        ? "File is empty"
        : file.size > maxSizeBytes
          ? `File is too large (${formatFileSize(file.size)}). Maximum size is ${formatFileSize(maxSizeBytes)}.`
          : null;
    setError(problem);
    if (!problem) onFile(file);
  }

  function drag(e: DragEvent, delta: 1 | -1) {
    e.preventDefault();
    e.stopPropagation();
    if (disabled && delta === 1) return;
    dragDepth.current = Math.max(0, dragDepth.current + delta);
    setIsDragOver(dragDepth.current > 0);
  }

  const state = isDragOver ? "dragging" : currentFile ? "chosen" : "idle";

  return (
    <div>
      <label
        data-state={state}
        aria-disabled={disabled}
        onDragEnter={(e) => drag(e, 1)}
        onDragLeave={(e) => drag(e, -1)}
        onDragOver={(e) => {
          e.preventDefault();
          e.dataTransfer.dropEffect = disabled ? "none" : "copy";
        }}
        onDrop={(e) => {
          e.preventDefault();
          e.stopPropagation();
          dragDepth.current = 0;
          setIsDragOver(false);
          if (!disabled) take(e.dataTransfer.files[0]);
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            inputRef.current?.click();
          }
        }}
        tabIndex={disabled ? -1 : 0}
        aria-describedby={currentFile ? undefined : "dropzone-help"}
        className={cn(
          "group flex min-h-32 cursor-pointer flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed border-border bg-card px-6 py-8 transition-colors hover:bg-muted/50",
          "data-[state=chosen]:border-solid data-[state=chosen]:border-input data-[state=chosen]:hover:bg-card",
          "data-[state=dragging]:border-primary data-[state=dragging]:bg-accent",
          "aria-disabled:cursor-not-allowed aria-disabled:opacity-50",
        )}
      >
        <input
          type="file"
          accept={accept}
          onChange={(e) => {
            take(e.target.files?.[0]);
            e.target.value = "";
          }}
          ref={inputRef}
          disabled={disabled}
          className="sr-only"
          tabIndex={-1}
          aria-hidden="true"
        />

        {currentFile ? (
          <>
            <FileText className="size-6 text-primary" />
            <div className="flex flex-col items-center gap-0.5">
              <span className="max-w-[20rem] truncate text-sm font-medium text-foreground">
                {currentFile.name}
              </span>
              <span className="text-xs text-muted-foreground tabular-nums">
                {formatFileSize(currentFile.size)}
              </span>
            </div>
            <span className={cn(textLinkClass, "text-xs")}>Change file</span>
          </>
        ) : (
          <>
            <UploadCloud className="size-8 text-muted-foreground transition-transform duration-200 group-data-[state=dragging]:scale-110" />
            <span className="text-sm text-muted-foreground pointer-coarse:hidden">
              Drop your CSV here, or click to browse
            </span>
            <span className="hidden text-sm text-muted-foreground pointer-coarse:inline">
              Choose a CSV
            </span>
            <span
              id="dropzone-help"
              className="text-xs text-muted-foreground/70"
            >
              {accept} files only
            </span>
          </>
        )}
      </label>

      {error && (
        <Banner
          tone="destructive"
          role="alert"
          title={error}
          className="mt-2"
        />
      )}
    </div>
  );
}
