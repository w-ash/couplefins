import { useId, useState } from "react";
import type { HistoryEntryResponse } from "@/api/generated/model";
import { useGetHistory } from "@/api/generated/work/work";
import { DisclosureButton } from "@/components/ExpandChevron";
import { Loaded } from "@/components/Page";
import { Pill } from "@/components/Pill";
import { Section, SectionEmpty, SectionList } from "@/components/Section";
import { formatDateTime } from "@/lib/format";

/**
 * A record's history behind a tap, newest first, in the server's words; it loads when
 * it opens. `label` names the button that shows and hides it.
 */
export function HistoryList({
  recordId,
  label,
}: {
  recordId: string;
  label: string;
}) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  return (
    <>
      <DisclosureButton
        expanded={open}
        onToggle={() => setOpen(!open)}
        controls={open ? listId : undefined}
      >
        {label}
      </DisclosureButton>
      {open && (
        <div id={listId}>
          <Changes recordId={recordId} />
        </div>
      )}
    </>
  );
}

/** A page's own record's history, in a card at its foot. */
export function HistorySection({ recordId }: { recordId: string }) {
  return (
    <Section id="work-history" title="History">
      <HistoryList recordId={recordId} label="What changed, and why" />
    </Section>
  );
}

function Changes({ recordId }: { recordId: string }) {
  const query = useGetHistory(recordId);
  return (
    <Loaded query={query} label="Loading changes..." inline>
      {({ entries, agents_note }) =>
        entries.length === 0 ? (
          <SectionEmpty>No changes yet.</SectionEmpty>
        ) : (
          <>
            <SectionList ordered>
              {entries.map((entry) => (
                <Entry key={entry.changes[0].id} entry={entry} />
              ))}
            </SectionList>
            {agents_note && (
              <p className="pt-2 text-xs text-muted-foreground">
                {agents_note}
              </p>
            )}
          </>
        )
      }
    </Loaded>
  );
}

/** One write: what happened and when, why, then who made it. */
function Entry({ entry }: { entry: HistoryEntryResponse }) {
  return (
    <li className="space-y-1 py-3 text-sm">
      <div className="flex items-baseline justify-between gap-4">
        <p className="min-w-0 font-medium text-foreground">
          {entry.headline}
          {entry.state && (
            <>
              {" "}
              <Pill>{entry.state}</Pill>
            </>
          )}
        </p>
        <time
          dateTime={entry.at}
          title={formatDateTime(entry.at)}
          className="shrink-0 text-xs text-muted-foreground"
        >
          {entry.day}
        </time>
      </div>
      {entry.details.length > 0 && (
        <ul className="text-muted-foreground">
          {entry.details.map((detail) => (
            <li key={detail} className="whitespace-pre-line">
              {detail}
            </li>
          ))}
        </ul>
      )}
      {entry.why && <p className="text-foreground">{entry.why}</p>}
      <p className="text-xs text-muted-foreground">{entry.by}</p>
    </li>
  );
}
