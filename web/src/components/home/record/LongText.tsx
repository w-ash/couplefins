import { useId, useLayoutEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { DisclosureButton } from "@/components/ExpandChevron";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";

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
  const view = scrollerOf(el)?.getBoundingClientRect().top ?? 0;
  const clear = Number.parseFloat(getComputedStyle(el).scrollMarginTop) || 0;
  if (el.getBoundingClientRect().top < view + clear) {
    el.scrollIntoView({ block: "start" });
  }
}

/**
 * A free text in its box, a paragraph per line. A text of more than 12 lines shows its
 * first 10, the last one faded, with a button that shows the rest and hides it again.
 */
export function LongText({ text }: { text: string }) {
  const id = useId();
  const box = useRef<HTMLDivElement>(null);
  const body = useRef<HTMLDivElement>(null);
  const [fold, setFold] = useState<number | null>(null);
  const [open, setOpen] = useState(false);
  const paragraphs = text.split(/\n+/).filter((line) => line.trim());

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
  return (
    <div
      ref={box}
      className="scroll-mt-20 rounded-lg border border-border-muted bg-background px-3 py-2.5"
    >
      <div
        ref={body}
        id={id}
        className={cn(
          "space-y-4 text-sm text-foreground wrap-anywhere",
          folded &&
            "overflow-hidden [mask-image:linear-gradient(to_bottom,black_calc(100%-1lh),transparent)]",
        )}
        style={folded ? { maxHeight: fold } : undefined}
      >
        {paragraphs.map((paragraph, i) => (
          // A paragraph's place is its identity: the text is never reordered.
          // biome-ignore lint/suspicious/noArrayIndexKey: as above.
          <p key={i}>{paragraph}</p>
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
