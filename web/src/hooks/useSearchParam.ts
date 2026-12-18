import { useCallback, useLayoutEffect } from "react";
import { useSearchParams } from "react-router";

/**
 * The search string as last written or rendered. The router's params, and a handler's
 * copy of them, lag behind a write until the router renders again, so every write
 * builds on this one instead.
 */
let latest = "";

/**
 * Read and write one URL search param. Setting the default (or null) deletes the param,
 * so URLs stay clean. A write replaces the history entry. Each write builds on the params
 * as they are when it is called, so writes in one handler all land, across an `await` too.
 */
export function useSearchParam(
  key: string,
  defaultValue = "",
): [value: string, setValue: (v: string | null) => void] {
  const [searchParams, setSearchParams] = useSearchParams();
  const value = searchParams.get(key) ?? defaultValue;

  useLayoutEffect(() => {
    latest = searchParams.toString();
  }, [searchParams]);

  const setValue = useCallback(
    (v: string | null) => {
      const next = new URLSearchParams(latest);
      if (v === null || v === defaultValue) next.delete(key);
      else next.set(key, v);
      latest = next.toString();
      setSearchParams(next, { replace: true });
    },
    [setSearchParams, key, defaultValue],
  );

  return [value, setValue];
}
