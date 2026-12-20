import {
  type MouseEvent,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { flushSync } from "react-dom";
import { DisclosureButton } from "@/components/ExpandChevron";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";

/** The box of a long text. */
export const LONG_TEXT_BOX =
  "rounded-lg border border-border-muted bg-background px-3 py-2.5 text-sm max-md:text-base";

/** A text of more than this many lines folds; up to it, it shows whole. */
const FOLD_OVER = 12;
/** The lines a folded text shows. */
const SHOWN = 10;

/**
 * Where the first `SHOWN` lines of `el`'s text end, in px from its top, for a text of
 * more than `FOLD_OVER` lines; null for a shorter one. Lines count in each paragraph's
 * own height, so the space between paragraphs is no line, and the end is never inside
 * a line.
 */
function foldOf(el: HTMLElement): number | null {
  const line = Number.parseFloat(getComputedStyle(el).lineHeight);
  const top = el.getBoundingClientRect().top;
  let lines = 0;
  let end: number | null = null;
  for (const p of el.children as HTMLCollectionOf<HTMLElement>) {
    const own = Math.round(p.offsetHeight / line);
    if (end === null && lines + own >= SHOWN) {
      end = p.getBoundingClientRect().top - top + (SHOWN - lines) * line;
    }
    lines += own;
  }
  return lines > FOLD_OVER ? end : null;
}

/** The scroller `el` sits in, or none where the page itself scrolls. */
function scrollerOf(el: HTMLElement): HTMLElement | null {
  for (let p = el.parentElement; p; p = p.parentElement) {
    if (/auto|scroll/.test(getComputedStyle(p).overflowY)) return p;
  }
  return null;
}

/** Brings `el`'s start into view where its top has gone above its scroller's view. */
function keepStartInView(el: HTMLElement) {
  const scroller = scrollerOf(el);
  const view = scroller?.getBoundingClientRect().top ?? 0;
  const px = (length: string) => Number.parseFloat(length) || 0;
  const clear =
    px(getComputedStyle(el).scrollMarginTop) +
    (scroller ? px(getComputedStyle(scroller).scrollPaddingTop) : 0);
  if (el.getBoundingClientRect().top < view + clear) {
    el.scrollIntoView({ block: "start" });
  }
}

/** A paragraph of a text, and its place there. */
type Paragraph = { words: string; at: number };

/**
 * The place in the text of the point `x`, `y` over its paragraphs `drawn`; its end for a
 * point past them.
 */
function placeAt(
  paragraphs: Paragraph[],
  drawn: HTMLElement,
  x: number,
  y: number,
): number {
  const caret = document.caretPositionFromPoint?.(x, y);
  const range = caret ? null : document.caretRangeFromPoint?.(x, y);
  const node = caret?.offsetNode ?? range?.startContainer ?? null;
  const own =
    paragraphs[[...drawn.children].findIndex((p) => p.contains(node))];
  if (own) return own.at + (caret?.offset ?? range?.startOffset ?? 0);
  const last = paragraphs.at(-1);
  return last ? last.at + last.words.length : 0;
}

/**
 * A free text in its box, a paragraph per line. A text of more than 12 lines shows its
 * first 10, the last one faded, with a button that shows the rest and hides it again.
 * A press on it, which selects no words, gives `onPress` the place in the text.
 */
export function LongText({
  text,
  onPress,
}: {
  text: string;
  onPress: (place: number) => void;
}) {
  const id = useId();
  const box = useRef<HTMLDivElement>(null);
  const body = useRef<HTMLDivElement>(null);
  const [fold, setFold] = useState<number | null>(null);
  const [open, setOpen] = useState(false);
  const paragraphs = [...text.matchAll(/[^\n]+/g)]
    .map((m): Paragraph => ({ words: m[0], at: m.index }))
    .filter((p) => p.words.trim());

  // Measured before the first paint, and again when the width or the font changes.
  // biome-ignore lint/correctness/useExhaustiveDependencies: a new text is measured anew.
  useLayoutEffect(() => {
    const el = body.current;
    if (!el) return;
    const measure = () => setFold(foldOf(el));
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    void document.fonts?.ready.then(measure);
    return () => observer.disconnect();
  }, [text]);

  const folded = fold !== null && !open;
  const toggle = () => {
    flushSync(() => setOpen(!open));
    if (open && box.current) keepStartInView(box.current);
  };
  const press = (e: MouseEvent) => {
    if (!body.current || (e.target as Element).closest("button")) return;
    if (window.getSelection()?.toString()) return;
    onPress(placeAt(paragraphs, body.current, e.clientX, e.clientY));
  };
  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: the press opens the editor's own field, which Tab reaches.
    // biome-ignore lint/a11y/useKeyWithClickEvents: as above.
    <div
      ref={box}
      onClick={press}
      className={cn(LONG_TEXT_BOX, "cursor-text max-md:scroll-mt-20")}
    >
      <div
        ref={body}
        id={id}
        className={cn(
          "space-y-4 text-foreground wrap-anywhere",
          folded &&
            "overflow-hidden [mask-image:linear-gradient(to_bottom,black_calc(100%-1lh),transparent)]",
        )}
        style={folded ? { maxHeight: fold } : undefined}
      >
        {paragraphs.map((paragraph, i) => (
          // A paragraph's place is its identity: the text is never reordered.
          // biome-ignore lint/suspicious/noArrayIndexKey: as above.
          <p key={i}>{paragraph.words}</p>
        ))}
      </div>
      {fold !== null && (
        <DisclosureButton
          expanded={open}
          onToggle={toggle}
          controls={id}
          className="mt-1"
        >
          {W[open ? "record.show_less" : "record.show_more"]}
        </DisclosureButton>
      )}
    </div>
  );
}
