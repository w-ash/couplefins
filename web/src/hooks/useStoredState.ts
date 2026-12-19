import { useCallback, useRef, useSyncExternalStore } from "react";

export type StorageArea = "local" | "session";

export interface StoredOptions<T> {
  storage?: StorageArea;
  /** Accepts a stored value; anything else reads as the default. By default, the default's type. */
  valid?: (value: unknown) => value is T;
}

/** Writes the browser refused (storage full or blocked), null for a removal; reads see them first. */
const memory = new Map<string, string | null>();
const listeners = new Map<string, Set<() => void>>();
/** The last raw value read per key, with what it parsed to, so a read returns a stable value. */
const parsed = new Map<
  string,
  { raw: string; asString: boolean; value: unknown }
>();
const INVALID = Symbol("invalid");

const slot = (key: string, storage: StorageArea) => `${storage}:${key}`;
const area = (storage: StorageArea) =>
  storage === "local" ? window.localStorage : window.sessionStorage;

function readRaw(key: string, storage: StorageArea): string | null {
  const id = slot(key, storage);
  if (memory.has(id)) return memory.get(id) ?? null;
  try {
    return area(storage).getItem(key);
  } catch {
    return null;
  }
}

function sameType<T>(fallback: T) {
  return (value: unknown): value is T =>
    Array.isArray(fallback)
      ? Array.isArray(value)
      : typeof value === typeof fallback &&
        (fallback === null) === (value === null);
}

/**
 * A string is stored as it is, so a script outside React (the theme before first
 * paint) can read it; any other value is stored as JSON.
 */
function decode(raw: string, asString: boolean): unknown {
  if (asString) return raw;
  try {
    return JSON.parse(raw);
  } catch {
    return INVALID;
  }
}

/** The stored value of `key`, or `fallback` when none is stored or it is not valid. */
export function readStored<T>(
  key: string,
  fallback: T,
  { storage = "local", valid = sameType(fallback) }: StoredOptions<T> = {},
): T {
  const raw = readRaw(key, storage);
  if (raw === null) return fallback;
  const id = slot(key, storage);
  const asString = typeof fallback === "string";
  let hit = parsed.get(id);
  if (hit?.raw !== raw || hit.asString !== asString) {
    hit = { raw, asString, value: decode(raw, asString) };
    parsed.set(id, hit);
  }
  return hit.value !== INVALID && valid(hit.value) ? hit.value : fallback;
}

/** Stores `value` under `key` (null removes it) and tells this tab's readers. */
export function writeStored<T>(
  key: string,
  value: T | null,
  storage: StorageArea = "local",
): void {
  const id = slot(key, storage);
  const raw =
    value === null
      ? null
      : typeof value === "string"
        ? value
        : JSON.stringify(value);
  try {
    if (raw === null) area(storage).removeItem(key);
    else area(storage).setItem(key, raw);
    memory.delete(id);
  } catch {
    memory.set(id, raw);
  }
  for (const listener of listeners.get(id) ?? []) listener();
}

/**
 * State kept in the browser's local or session storage under `key`. Every reader of a
 * key in this tab stays in step. A missing or bad stored value reads as `defaultValue`.
 */
export function useStoredState<T>(
  key: string,
  defaultValue: T,
  options: StoredOptions<T> = {},
): [value: T, setValue: (next: T | ((prev: T) => T)) => void] {
  const { storage = "local", valid } = options;
  const id = slot(key, storage);
  const subscribe = useCallback(
    (onChange: () => void) => {
      const set = listeners.get(id) ?? new Set();
      listeners.set(id, set);
      set.add(onChange);
      return () => {
        set.delete(onChange);
      };
    },
    [id],
  );
  const read = () => readStored(key, defaultValue, { storage, valid });
  const value = useSyncExternalStore(subscribe, read);
  // The setter reads the latest default and guard, so an inline object does not renew it.
  const readRef = useRef(read);
  readRef.current = read;

  const setValue = useCallback(
    (next: T | ((prev: T) => T)) =>
      writeStored(
        key,
        typeof next === "function"
          ? (next as (prev: T) => T)(readRef.current())
          : next,
        storage,
      ),
    [key, storage],
  );

  return [value, setValue];
}
