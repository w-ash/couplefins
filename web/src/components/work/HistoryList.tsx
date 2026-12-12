import type { ChangeResponse } from "@/api/generated/model";
import { useGetHistory } from "@/api/generated/work/work";
import { Loaded } from "@/components/Page";
import { Pill } from "@/components/Pill";
import { Section, SectionEmpty, SectionList } from "@/components/Section";
import { formatDateTime } from "@/lib/format";
import { changeAuthor, changeState, changeWords } from "@/lib/work";

interface Entry {
  key: string;
  first: ChangeResponse;
  lines: string[];
}

/** Changes written together (same time, author, why, and standing) read as one entry. */
function entries(
  changes: ChangeResponse[],
  names: Map<string, string>,
): Entry[] {
  const out: Entry[] = [];
  for (const c of changes) {
    const words = changeWords(c, names);
    if (!words) continue;
    const key = `${c.at}|${changeAuthor(c, names)}|${c.why}|${changeState(c, names)}`;
    const last = out.at(-1);
    if (last?.key === key) last.lines.push(words);
    else out.push({ key, first: c, lines: [words] });
  }
  return out;
}

/**
 * A record's changes from the change log, newest first, each with who, why, and where
 * it stands: held for whom, undone, or applied or refused by its settler. `bare` drops
 * the card, for a row that opens in place.
 */
export function HistoryList({
  recordId,
  names,
  bare = false,
}: {
  recordId: string;
  names: Map<string, string>;
  bare?: boolean;
}) {
  const query = useGetHistory(recordId);
  const body = (
    <Loaded query={query} label="Loading changes..." inline>
      {(changes) => {
        const list = entries(changes, names);
        return list.length === 0 ? (
          <SectionEmpty>No changes yet.</SectionEmpty>
        ) : (
          <SectionList ordered>
            {list.map(({ key, first, lines }) => {
              const state = changeState(first, names);
              return (
                <li key={key} className="space-y-1 py-2.5 text-sm">
                  <p className="flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
                    <span className="font-medium text-foreground">
                      {changeAuthor(first, names)}
                    </span>
                    {first.source && <span>{first.source}</span>}
                    <time dateTime={first.at}>{formatDateTime(first.at)}</time>
                    {state && <Pill>{state}</Pill>}
                  </p>
                  <p className="text-foreground">{first.why}</p>
                  <ul className="text-muted-foreground">
                    {lines.map((line, i) => (
                      // biome-ignore lint/suspicious/noArrayIndexKey: lines of one entry never reorder
                      <li key={i}>{line}</li>
                    ))}
                  </ul>
                </li>
              );
            })}
          </SectionList>
        );
      }}
    </Loaded>
  );
  if (bare) {
    return (
      <div className="space-y-1">
        <h3 className="text-sm font-medium text-foreground">History</h3>
        {body}
      </div>
    );
  }
  return (
    <Section id="work-history" title="History">
      {body}
    </Section>
  );
}
