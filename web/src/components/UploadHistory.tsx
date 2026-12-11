import { useState } from "react";
import type { UploadHistoryEntryResponse } from "@/api/generated/model";
import { useUploadHistory } from "@/api/generated/uploads/uploads";
import { DisclosureButton } from "@/components/ExpandChevron";
import { Loaded } from "@/components/Page";
import { PersonBadge } from "@/components/PersonBadge";
import { Section, SectionEmpty, SectionList } from "@/components/Section";
import { formatDateRange, formatRelativeTime, plural } from "@/lib/format";
import { getPersonAccentColor } from "@/lib/persons";

const INITIAL_LIMIT = 6;

function HistoryEntry({
  entry,
  personIndex,
}: {
  entry: UploadHistoryEntryResponse;
  personIndex: number;
}) {
  const dateRange = formatDateRange(
    entry.date_range_start,
    entry.date_range_end,
  );

  return (
    <li className="py-3">
      <div className="flex items-center gap-2">
        <PersonBadge
          name={entry.person_name}
          accentColor={getPersonAccentColor(personIndex)}
          size="xs"
        />
        <span className="min-w-0 truncate text-sm font-medium text-foreground">
          {entry.filename}
        </span>
        <span className="ml-auto shrink-0 text-xs text-muted-foreground">
          {formatRelativeTime(entry.uploaded_at)}
        </span>
      </div>
      <div className="mt-1 flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
        <span className="tabular-nums">
          {plural("transaction", entry.transaction_count)}
        </span>
        {entry.household_count > 0 && (
          <>
            <span aria-hidden>&middot;</span>
            <span className="tabular-nums">
              {entry.household_count} household
            </span>
          </>
        )}
        {dateRange && (
          <>
            <span aria-hidden>&middot;</span>
            <span className="tabular-nums">{dateRange}</span>
          </>
        )}
      </div>
    </li>
  );
}

export function UploadHistory() {
  const query = useUploadHistory();
  return (
    <Section title="Past Uploads" className="mt-8">
      <Loaded query={query} label="Loading upload history..." inline>
        {({ entries }) =>
          entries.length === 0 ? (
            <SectionEmpty>No uploads yet.</SectionEmpty>
          ) : (
            <HistoryEntries entries={entries} />
          )
        }
      </Loaded>
    </Section>
  );
}

function HistoryEntries({
  entries,
}: {
  entries: UploadHistoryEntryResponse[];
}) {
  const [expanded, setExpanded] = useState(false);

  // Build person index map from unique person_ids in order of appearance
  const personIndexMap = new Map<string, number>();
  for (const e of entries) {
    if (!personIndexMap.has(e.person_id)) {
      personIndexMap.set(e.person_id, personIndexMap.size);
    }
  }

  const visible = expanded ? entries : entries.slice(0, INITIAL_LIMIT);
  const remaining = entries.length - INITIAL_LIMIT;

  return (
    <>
      <SectionList>
        {visible.map((entry) => (
          <HistoryEntry
            key={entry.upload_id}
            entry={entry}
            personIndex={personIndexMap.get(entry.person_id) ?? 0}
          />
        ))}
      </SectionList>

      {remaining > 0 && (
        <DisclosureButton
          expanded={expanded}
          onToggle={() => setExpanded(!expanded)}
          className="mt-2"
        >
          {expanded ? "Show fewer" : `Show older uploads (${remaining} more)`}
        </DisclosureButton>
      )}
    </>
  );
}
