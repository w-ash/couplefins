import { type RefObject, useLayoutEffect, useRef } from "react";
import { useLocation } from "react-router";
import { useIsMobile } from "@/hooks/useIsMobile";
import { useScrollRestore } from "@/hooks/useScrollRestore";

/** The app's `<main>`, the one scroller of a phone's page. */
const MAIN: RefObject<HTMLElement | null> = {
  get current() {
    return document.getElementById("main-content");
  },
};

/**
 * On the phone, `<main>` scrolls the page: each history entry starts at its top, and
 * Back or a reload returns it to its place once `ready`; focus lost with the page left
 * goes to the page's heading. Put it first in its page, so the place is kept before the
 * page's content goes.
 */
export function MainScroll({ ready }: { ready: boolean }) {
  const phone = useIsMobile();
  const { key } = useLocation();
  return phone ? <Place key={key} ready={ready} /> : null;
}

/** The foot of a phone's page: room for its last row to come clear of the toast. */
export const MainFoot = () => <div aria-hidden className="h-17 shrink-0" />;

function Place({ ready }: { ready: boolean }) {
  // Once, so a remount of the same entry never undoes the place put back.
  const started = useRef(false);
  useLayoutEffect(() => {
    if (started.current || !MAIN.current) return;
    started.current = true;
    MAIN.current.scrollTop = 0;
    // Focus that left with the page before (Back from a record) goes to this page's heading.
    if (document.activeElement === document.body) {
      MAIN.current
        .querySelector<HTMLElement>("h1")
        ?.focus({ preventScroll: true });
    }
  }, []);
  useScrollRestore(MAIN, "main", ready);
  return null;
}
