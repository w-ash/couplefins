import { type ReactNode, useEffect, useId, useState } from "react";
import { flushSync } from "react-dom";
import { Button } from "@/components/Button";
import { DisclosureButton } from "@/components/ExpandChevron";
import { Section, SectionList } from "@/components/Section";
import { useRevealForFocus } from "@/hooks/useKeepFocus";
import { SORT_AGAIN, useStableOrder } from "@/hooks/useStableOrder";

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
 * by itself when it holds an item `reveal` names, or a row that takes focus back.
 */
function Folded<T>({
  listId,
  items,
  itemId,
  reveal,
  children,
}: {
  listId: string;
  items: T[];
  itemId: (item: T) => string;
  reveal?: (item: T) => boolean;
  children: (item: T) => ReactNode;
}) {
  const [open, setOpen] = useFold(
    reveal !== undefined && items.slice(FOLD).some(reveal),
  );
  useRevealForFocus(open ? [] : items.slice(FOLD).map(itemId), () =>
    flushSync(() => setOpen(true)),
  );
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

/**
 * A first-view section: its lines, folded after five; nothing when it has none. Lines
 * keep the order they were shown in while the page is open; when the server orders them
 * otherwise, "Sort again" applies its order.
 */
export function FirstViewSection<T>({
  id,
  title,
  items,
  itemId,
  resetKey,
  reveal,
  action,
  children,
  footer,
}: {
  id: string;
  title: string;
  items: T[];
  itemId: (item: T) => string;
  /** The page's subject: a new one shows the server's order. */
  resetKey?: string;
  reveal?: (item: T) => boolean;
  action?: ReactNode;
  children: (item: T) => ReactNode;
  footer?: ReactNode;
}) {
  const listId = useId();
  const order = useStableOrder(items, { id: itemId, resetKey });
  const [sorted, setSorted] = useState(false);
  // "Sort again" leaves once it ran, so focus moves to the first line.
  useEffect(() => {
    if (!sorted) return;
    setSorted(false);
    document
      .getElementById(listId)
      ?.querySelector<HTMLElement>("a[href], button")
      ?.focus({ preventScroll: true });
  }, [sorted, listId]);
  if (items.length === 0 && !footer) return null;
  const sortAgain = order.stale && (
    // Its negative margin keeps the header's height, so nothing under it moves.
    <Button
      variant="quiet"
      tone="muted"
      className="-my-2 sm:my-0"
      onClick={() => {
        order.sortAgain();
        setSorted(true);
      }}
    >
      {SORT_AGAIN}
    </Button>
  );
  return (
    <Section
      id={id}
      title={title}
      action={
        (sortAgain || action) && (
          <>
            {sortAgain}
            {action}
          </>
        )
      }
    >
      {items.length > 0 && (
        <Folded
          listId={listId}
          items={order.rows}
          itemId={itemId}
          reveal={reveal}
        >
          {children}
        </Folded>
      )}
      {footer}
    </Section>
  );
}
