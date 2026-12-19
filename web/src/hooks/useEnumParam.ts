import { useSearchParam } from "./useSearchParam";

/**
 * Read and write a single URL search param validated against a fixed set of values.
 * Deletes the param when the value matches the default (keeps URLs clean).
 */
export function useEnumParam<T extends string>(
  key: string,
  validValues: Set<T>,
  defaultValue: T,
): [value: T, setValue: (v: T) => void] {
  const [raw, setValue] = useSearchParam(key, defaultValue);
  const value = validValues.has(raw as T) ? (raw as T) : defaultValue;
  return [value, setValue];
}
