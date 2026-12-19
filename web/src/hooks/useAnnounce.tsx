import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";

const AnnounceContext = createContext<((text: string) => void) | null>(null);

/** The time between two changes of the region, so each change is heard. */
const STEP_MS = 100;

/**
 * The one polite live region of a page, which `useAnnounce` speaks through. Mount it
 * once. Words are said in turn: each is cleared first and set a step later, so the same
 * words again are read again, and words said in one tick are all read.
 */
export function AnnounceProvider({ children }: { children: ReactNode }) {
  const [text, setText] = useState("");
  const queue = useRef<string[]>([]);
  const timer = useRef<number | undefined>(undefined);
  useEffect(
    () => () => {
      window.clearTimeout(timer.current);
      timer.current = undefined;
    },
    [],
  );

  const speakNext = useCallback(() => {
    const next = queue.current.shift();
    if (next === undefined) {
      timer.current = undefined;
      return;
    }
    setText("");
    timer.current = window.setTimeout(() => {
      setText(next);
      timer.current = window.setTimeout(speakNext, STEP_MS);
    }, STEP_MS);
  }, []);

  const announce = useCallback(
    (next: string) => {
      queue.current.push(next);
      if (timer.current === undefined) speakNext();
    },
    [speakNext],
  );

  return (
    <AnnounceContext value={announce}>
      {children}
      <div
        role="status"
        aria-live="polite"
        aria-atomic="true"
        className="sr-only"
      >
        {text}
      </div>
    </AnnounceContext>
  );
}

function unheard(text: string) {
  if (import.meta.env.DEV) {
    console.warn(`useAnnounce has no AnnounceProvider; not said: ${text}`);
  }
}

/** Speaks words in the page's live region. */
export function useAnnounce(): (text: string) => void {
  return useContext(AnnounceContext) ?? unheard;
}
