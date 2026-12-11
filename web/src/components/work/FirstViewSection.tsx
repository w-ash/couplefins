import type { FirstViewSection as Section } from "@/api/generated/model";
import { Card } from "@/components/Card";
import { SectionHeader } from "@/components/SectionHeader";
import { WorkLine } from "./WorkLine";

/** A first-view section: a few lines, then how many more there are. */
export function FirstViewSection({
  id,
  title,
  empty,
  section,
  whenLabel,
  detailLabel,
}: {
  id: string;
  title: string;
  empty: string;
  section: Section;
  whenLabel?: string;
  detailLabel?: string;
}) {
  return (
    <Card as="section" aria-labelledby={id}>
      <SectionHeader id={id} title={title} />
      {section.lines.length === 0 ? (
        <p className="mt-2 text-sm text-muted-foreground">{empty}</p>
      ) : (
        <ul className="mt-1 divide-y divide-border-muted">
          {section.lines.map((line) => (
            <WorkLine
              key={line.id}
              line={line}
              whenLabel={whenLabel}
              detailLabel={detailLabel}
            />
          ))}
        </ul>
      )}
      {section.more > 0 && (
        <p className="mt-2 text-xs text-muted-foreground">
          And {section.more} more
        </p>
      )}
    </Card>
  );
}
