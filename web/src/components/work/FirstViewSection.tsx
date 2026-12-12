import { type ReactNode, useId, useState } from "react";
import { DisclosureButton } from "@/components/ExpandChevron";
import { Section, SectionList } from "@/components/Section";

const FOLD = 5;

/** The first few of `items`, and a button that opens the rest in place. */
export function Folded<T>({
  items,
  children,
}: {
  items: T[];
  children: (item: T) => ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const hidden = Math.max(items.length - FOLD, 0);
  const shown = open ? items : items.slice(0, FOLD);
  return (
    <>
      <SectionList id={listId}>{shown.map(children)}</SectionList>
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
    </>
  );
}

/** A first-view section: its lines, folded after five; nothing when it has none. */
export function FirstViewSection<T>({
  id,
  title,
  items,
  action,
  children,
  footer,
}: {
  id: string;
  title: string;
  items: T[];
  action?: ReactNode;
  children: (item: T) => ReactNode;
  footer?: ReactNode;
}) {
  if (items.length === 0 && !footer) return null;
  return (
    <Section id={id} title={title} action={action}>
      {items.length > 0 && <Folded items={items}>{children}</Folded>}
      {footer}
    </Section>
  );
}
