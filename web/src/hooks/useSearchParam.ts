import {
  createContext,
  useCallback,
  useContext,
  useLayoutEffect,
  useMemo,
  useRef,
} from "react";
import {
  type Location,
  type NavigateOptions,
  useNavigate,
  useSearchParams,
} from "react-router";

/**
 * The address bar's location, where the routes render another: the list under an open
 * record panel, whose location the address's state holds as `background`.
 */
const AddressLocation = createContext<Location | null>(null);

/** Gives the hooks inside it the address bar's location. */
export const AddressLocationProvider = AddressLocation.Provider;

/** The address bar's location, as `AddressLocationProvider` gives it; null outside one. */
export function useAddressLocation(): Location | null {
  return useContext(AddressLocation);
}

/** The location a panel's address holds in its state, if it holds one. */
export function backgroundOf(location: Location | null): Location | null {
  const state = location?.state as { background?: Location } | null;
  return state?.background ?? null;
}

/**
 * The search string as last written or rendered. The router's params, and a handler's
 * copy of them, lag behind a write until the router renders again, so every write
 * builds on this one instead.
 */
let latest = "";

/** Changes the URL's search params; `edit` gets a copy of the latest to change in place. */
export type EditSearchParams = (
  edit: (params: URLSearchParams) => void,
  options?: NavigateOptions,
) => void;

/**
 * The URL's search params and the one writer of them. Each write builds on the params
 * as they are when it is called, so writes in one handler all land, in any order and
 * across an `await`. Every hook that writes the URL writes through this. Under an open
 * record panel the params are the list's: a write goes into the address's `background`,
 * and the address and the panel stay.
 */
export function useEditSearchParams(): [URLSearchParams, EditSearchParams] {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const address = useRef<Location | null>(null);
  address.current = useAddressLocation();

  useLayoutEffect(() => {
    latest = searchParams.toString();
  }, [searchParams]);

  const editSearchParams = useCallback<EditSearchParams>(
    (edit, options) => {
      const next = new URLSearchParams(latest);
      edit(next);
      latest = next.toString();
      const at = address.current;
      const background = backgroundOf(at);
      if (!at || !background) {
        setSearchParams(next, options);
        return;
      }
      navigate(
        { pathname: at.pathname, search: at.search, hash: at.hash },
        {
          replace: true,
          state: {
            ...(at.state as object),
            background: { ...background, search: latest ? `?${latest}` : "" },
          },
        },
      );
    },
    [setSearchParams, navigate],
  );

  return [searchParams, editSearchParams];
}

/**
 * Read and write one URL search param. Setting the default (or null) deletes the param,
 * so URLs stay clean. A write replaces the history entry.
 */
export function useSearchParam(
  key: string,
  defaultValue = "",
): [value: string, setValue: (v: string | null) => void] {
  const [searchParams, edit] = useEditSearchParams();
  const value = searchParams.get(key) ?? defaultValue;

  const setValue = useCallback(
    (v: string | null) =>
      edit(
        (next) => {
          if (v === null || v === defaultValue) next.delete(key);
          else next.set(key, v);
        },
        { replace: true },
      ),
    [edit, key, defaultValue],
  );

  return [value, setValue];
}

/**
 * Read and write a repeated URL search param, as `?filter=a&filter=b`. An empty list
 * deletes the param. A write replaces the history entry.
 */
export function useSearchParamList(
  key: string,
): [values: string[], setValues: (values: readonly string[]) => void] {
  const [searchParams, edit] = useEditSearchParams();
  const values = useMemo(() => searchParams.getAll(key), [searchParams, key]);

  const setValues = useCallback(
    (next: readonly string[]) =>
      edit(
        (params) => {
          params.delete(key);
          for (const v of next) params.append(key, v);
        },
        { replace: true },
      ),
    [edit, key],
  );

  return [values, setValues];
}
