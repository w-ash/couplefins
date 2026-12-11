import { useId, useState } from "react";
import type { FirstViewSection as FirstViewData } from "@/api/generated/model";
import { DisclosureButton } from "@/components/ExpandChevron";
import { Section, SectionEmpty, SectionList } from "@/components/Section";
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
  section: FirstViewData;
  whenLabel?: string;
  detailLabel?: string;
}) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const hidden = Math.max(section.lines.length - FOLD, 0);
  const shown = open ? section.lines : section.lines.slice(0, FOLD);
  return (
    <Section id={id} title={title}>
      {section.lines.length === 0 ? (
        <SectionEmpty>{empty}</SectionEmpty>
      ) : (
        <SectionList id={listId}>
          {shown.map((line) => (
            <WorkLine
              key={line.id}
              line={line}
              whenLabel={whenLabel}
              detailLabel={detailLabel}
            />
          ))}
        </SectionList>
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
    </Section>
  );
}
