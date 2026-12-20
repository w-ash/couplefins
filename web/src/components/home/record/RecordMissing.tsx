import {
  Circle,
  Diamond,
  FolderKanban,
  type LucideIcon,
  MapPin,
  Milestone,
  Users,
} from "lucide-react";
import type { ReactNode } from "react";
import { ApiError } from "@/api/client";
import type { LinkKind } from "@/api/generated/model";
import { NotLoaded, PageEmpty } from "@/components/PageStates";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import type { RecordFrame } from "./RecordBody";

const KIND_ICONS: Partial<Record<LinkKind, LucideIcon>> = {
  task: Circle,
  decision: Diamond,
  project: FolderKanban,
  party: Users,
  place: MapPin,
  phase: Milestone,
};

/** Whether a read failed because its record is not there (gone, merged, or never was). */
function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404;
}

/** The record to show: the last one read, unless the read now finds it gone. */
export function shownRecord<T>(query: {
  data: T | undefined;
  error: unknown;
}): T | undefined {
  return isNotFound(query.error) ? undefined : query.data;
}

/**
 * A record that is not there: the kind's icon and "Not found". With no kind, a path
 * that names no record.
 */
export function RecordNotFound({
  kind,
  size = "default",
}: {
  kind?: LinkKind;
  size?: "default" | "compact";
}) {
  const Icon = (kind && KIND_ICONS[kind]) ?? Circle;
  return (
    <PageEmpty
      size={size}
      icon={<Icon aria-hidden />}
      heading={W["record.not_found"]}
    />
  );
}

/**
 * A record's read as its frame shows it: `children`, the record, once read; else Not
 * found; else the error with Try again; else a quiet spinner. The page's states are
 * full size, the panel's and the phone's compact.
 */
export function RecordState({
  query,
  kind,
  frame,
  children,
}: {
  query: { data: unknown; error: unknown; refetch: () => unknown };
  kind: LinkKind;
  frame: RecordFrame;
  children: ReactNode;
}) {
  const page = frame === "page";
  if (shownRecord(query)) return children;
  if (isNotFound(query.error)) {
    return <RecordNotFound kind={kind} size={page ? "default" : "compact"} />;
  }
  return (
    <div className={cn(frame === "phone" && !query.error && "py-12")}>
      <NotLoaded
        inline={!page}
        error={query.error}
        onRetry={() => void query.refetch()}
      />
    </div>
  );
}
