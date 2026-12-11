import type { ChangeResponse } from "@/api/generated/model";
import { useGetHistory } from "@/api/generated/work/work";
import { Card } from "@/components/Card";
import { Loaded } from "@/components/Page";
import { Pill } from "@/components/Pill";
import { SectionHeader } from "@/components/SectionHeader";
import { formatDateTime } from "@/lib/format";
import { changeAuthor, changeWords } from "@/lib/work";

const STATE_WORDS: Record<string, string> = {
  held: "Held",
  undone: "Undone",
};

interface Entry {
  key: string;
  first: ChangeResponse;
  lines: string[];
}

/** Changes written together (same time, author, and why) read as one entry. */
function entries(
  changes: ChangeResponse[],
  names: Map<string, string>,
): Entry[] {
  const out: Entry[] = [];
  for (const c of changes) {
    const words = changeWords(c, names);
    if (!words) continue;
    const key = `${c.at}|${c.person_id ?? c.token_name}|${c.why}|${c.state}`;
    const last = out.at(-1);
    if (last?.key === key) last.lines.push(words);
    else out.push({ key, first: c, lines: [words] });
  }
  return out;
}

/** A record's changes from the change log, newest first. */
export function HistoryList({
  recordId,
  names,
}: {
  recordId: string;
  names: Map<string, string>;
}) {
  const query = useGetHistory(recordId);
  return (
    <Card as="section" aria-labelledby="work-history">
      <SectionHeader id="work-history" title="History" />
      <Loaded query={query} label="Loading changes..." inline>
        {(changes) => {
          const list = entries(changes, names);
          return list.length === 0 ? (
            <p className="mt-2 text-sm text-muted-foreground">
              No changes yet.
            </p>
          ) : (
            <ol className="mt-2 divide-y divide-border-muted">
              {list.map(({ key, first, lines }) => (
                <li key={key} className="space-y-1 py-2.5 text-sm">
                  <p className="flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
                    <span className="font-medium text-foreground">
                      {changeAuthor(first, names)}
                    </span>
                    {first.source && <span>{first.source}</span>}
                    <time dateTime={first.at}>{formatDateTime(first.at)}</time>
                    {STATE_WORDS[first.state] && (
                      <Pill>{STATE_WORDS[first.state]}</Pill>
                    )}
                  </p>
                  <p className="text-foreground">{first.why}</p>
                  <ul className="text-muted-foreground">
                    {lines.map((line, i) => (
                      // biome-ignore lint/suspicious/noArrayIndexKey: lines of one entry never reorder
                      <li key={i}>{line}</li>
                    ))}
                  </ul>
                </li>
              ))}
            </ol>
          );
        }}
      </Loaded>
    </Card>
  );
}
