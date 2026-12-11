import { useEffect, useState } from "react";
import { useLocation } from "react-router";

/** How long a row opened from a link stays highlighted. */
const HIGHLIGHT_MS = 2000;

/**
 * Scrolls to the row the URL's hash names once the rows are drawn, and returns that row's
 * id while it is highlighted.
 */
export function useRowFromHash(ready: boolean): string | null {
  const { hash } = useLocation();
  const target = hash.slice(1);
  const [lit, setLit] = useState<string | null>(null);
  useEffect(() => {
    if (!ready || !target) return;
    const row = document.getElementById(target);
    if (!row) return;
    row.scrollIntoView({ block: "center" });
    setLit(target);
    const timer = setTimeout(() => setLit(null), HIGHLIGHT_MS);
    return () => clearTimeout(timer);
  }, [ready, target]);
  return lit;
}
