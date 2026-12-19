import { type RefObject, useEffect, useLayoutEffect, useRef } from "react";
import { useLocation } from "react-router";
import { readStored, writeStored } from "./useStoredState";

const KEY = "couplefins:home:scroll";
/** How many places the map keeps, the newest last. */
const KEEP = 50;

type Places = Record<string, number>;

function save(id: string, top: number) {
  const places = { ...readStored<Places>(KEY, {}, { storage: "session" }) };
  delete places[id];
  places[id] = top;
  const ids = Object.keys(places);
  for (const old of ids.slice(0, Math.max(0, ids.length - KEEP))) {
    delete places[old];
  }
  writeStored(KEY, places, "session");
}

/**
 * Keeps a scroller's place for this history entry, so Back or a reload returns to it:
 * saved as it scrolls (once a frame) and as it goes, before the page around it leaves
 * (a scroller another page shares then still holds this page's place), and put back
 * once when `ready`. `scope` tells apart two scrollers of one page.
 */
export function useScrollRestore(
  ref: RefObject<HTMLElement | null>,
  scope: string,
  ready: boolean,
) {
  const id = `${useLocation().key}:${scope}`;
  const restored = useRef(false);

  useEffect(() => {
    const el = ref.current;
    if (!ready || !el || restored.current) return;
    restored.current = true;
    const top = readStored<Places>(KEY, {}, { storage: "session" })[id];
    if (top) el.scrollTop = top;
  }, [ref, id, ready]);

  useLayoutEffect(() => {
    const el = ref.current;
    if (!ready || !el) return;
    let frame = 0;
    const onScroll = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => save(id, el.scrollTop));
    };
    el.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      el.removeEventListener("scroll", onScroll);
      cancelAnimationFrame(frame);
      save(id, el.scrollTop);
    };
  }, [ref, id, ready]);
}
