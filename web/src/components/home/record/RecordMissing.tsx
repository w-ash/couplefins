import {
  Circle,
  Diamond,
  FolderKanban,
  type LucideIcon,
  MapPin,
  Milestone,
  Users,
} from "lucide-react";
import { ApiError } from "@/api/client";
import type { LinkKind } from "@/api/generated/model";
import { PageEmpty } from "@/components/PageStates";
import { W } from "@/lib/home-words";

const KIND_ICONS: Partial<Record<LinkKind, LucideIcon>> = {
  task: Circle,
  decision: Diamond,
  project: FolderKanban,
  party: Users,
  place: MapPin,
  phase: Milestone,
};

/** Whether a read failed because its record is not there (gone, merged, or never was). */
export function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404;
}

/** The record to show: the last one read, unless the read now finds it gone. */
export function shownRecord<T>(query: {
  data: T | undefined;
  error: unknown;
}): T | undefined {
  return isNotFound(query.error) ? undefined : query.data;
}

/** A record that is not there: the kind's icon and "Not found". */
export function RecordNotFound({
  kind,
  size = "default",
}: {
  kind: LinkKind;
  size?: "default" | "compact";
}) {
  const Icon = KIND_ICONS[kind] ?? Circle;
  return (
    <PageEmpty
      size={size}
      icon={<Icon aria-hidden />}
      heading={W["record.not_found"]}
    />
  );
}
