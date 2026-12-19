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
import { ApiError, errorText } from "@/api/client";
import type { LinkKind } from "@/api/generated/model";
import { InlineError } from "@/components/InlineError";
import {
  InlineLoading,
  PageEmpty,
  PageError,
  PageLoading,
} from "@/components/PageStates";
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
  const retry = () => void query.refetch();
  if (shownRecord(query)) return children;
  if (isNotFound(query.error)) {
    return <RecordNotFound kind={kind} size={page ? "default" : "compact"} />;
  }
  if (query.error) {
    return page ? (
      <PageError
        error={query.error}
        fallback={W["state.error"]}
        onRetry={retry}
      />
    ) : (
      <InlineError onRetry={retry}>
        {errorText(query.error, W["state.error"])}
      </InlineError>
    );
  }
  if (page) return <PageLoading quiet label={W["state.loading_name"]} />;
  const spinner = <InlineLoading quiet label={W["state.loading_name"]} />;
  return frame === "phone" ? <div className="py-12">{spinner}</div> : spinner;
}
