import { useId, useState } from "react";
import type { FirstViewSection as Section } from "@/api/generated/model";
import { Card } from "@/components/Card";
import { DisclosureButton } from "@/components/ExpandChevron";
import { SectionHeader } from "@/components/SectionHeader";
import { WorkLine } from "./WorkLine";

const FOLD = 5;

/** A first-view section: the first few lines, and a button that opens the rest. */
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
  const [open, setOpen] = useState(false);
  const listId = useId();
  const hidden = Math.max(section.lines.length - FOLD, 0);
  const shown = open ? section.lines : section.lines.slice(0, FOLD);
  return (
    <Card as="section" aria-labelledby={id}>
      <SectionHeader id={id} title={title} />
      {section.lines.length === 0 ? (
        <p className="mt-2 text-sm text-muted-foreground">{empty}</p>
      ) : (
        <ul id={listId} className="mt-1 divide-y divide-border-muted">
          {shown.map((line) => (
            <WorkLine
              key={line.id}
              line={line}
              whenLabel={whenLabel}
              detailLabel={detailLabel}
            />
          ))}
        </ul>
      )}
      {hidden > 0 && (
        <DisclosureButton
          expanded={open}
          onToggle={() => setOpen(!open)}
          controls={listId}
          className="mt-2"
        >
          {open ? "Show fewer" : `Show ${hidden} more`}
        </DisclosureButton>
      )}
    </Card>
  );
}
