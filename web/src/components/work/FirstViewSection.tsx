import { type ReactNode, useEffect, useId, useState } from "react";
import { DisclosureButton } from "@/components/ExpandChevron";
import { Section, SectionList } from "@/components/Section";

const FOLD = 5;

/** A fold's open state. It opens when `reveal` turns true, for a row a link names. */
export function useFold(reveal: boolean) {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (reveal) setOpen(true);
  }, [reveal]);
  return [open, setOpen] as const;
}

/**
 * The first few of `items`, and a button that opens the rest in place. The rest opens
 * by itself when it holds an item `reveal` names.
 */
export function Folded<T>({
  items,
  reveal,
  children,
}: {
  items: T[];
  reveal?: (item: T) => boolean;
  children: (item: T) => ReactNode;
}) {
  const [open, setOpen] = useFold(
    reveal !== undefined && items.slice(FOLD).some(reveal),
  );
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
  reveal,
  action,
  children,
  footer,
}: {
  id: string;
  title: string;
  items: T[];
  reveal?: (item: T) => boolean;
  action?: ReactNode;
  children: (item: T) => ReactNode;
  footer?: ReactNode;
}) {
  if (items.length === 0 && !footer) return null;
  return (
    <Section id={id} title={title} action={action}>
      {items.length > 0 && (
        <Folded items={items} reveal={reveal}>
          {children}
        </Folded>
      )}
      {footer}
    </Section>
  );
}
