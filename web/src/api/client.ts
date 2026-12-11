export class ApiError extends Error {
  status: number;
  code: string;
  details?: Record<string, string>;

  constructor(
    status: number,
    code: string,
    message: string,
    details?: Record<string, string>,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

/** The code of an error whose response carried no error body of the API's shape. */
const UNKNOWN_ERROR = "UNKNOWN_ERROR";

/**
 * A failed request in plain words: the server's message for a refusal (a 4xx), and the
 * fallback for anything else. A loop refusal names no items, so no ref reaches the page.
 */
export function errorText(error: unknown, fallback: string): string {
  if (
    !(error instanceof ApiError) ||
    error.status >= 500 ||
    error.code === UNKNOWN_ERROR
  )
    return fallback;
  if (error.code === "LOOP")
    return "That would make a loop: an item would end up waiting on itself, through its blockers or the items above it.";
  return error.message;
}

let onUnauthorized: (() => void) | null = null;

export function setOnUnauthorized(fn: () => void) {
  onUnauthorized = fn;
}

/** The API's error for a failed response. A non-JSON body gets the fallbacks. */
export async function apiError(
  response: Response,
  fallbackCode: string,
  fallbackMessage: string,
): Promise<ApiError> {
  let error:
    | { code?: string; message?: string; details?: Record<string, string> }
    | undefined;
  try {
    error = ((await response.json()) as { error?: typeof error })?.error;
  } catch {
    // A gateway can answer with HTML or nothing.
  }
  return new ApiError(
    response.status,
    error?.code ?? fallbackCode,
    error?.message ?? fallbackMessage,
    error?.details,
  );
}

export async function customFetch<T>(
  url: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await fetch(url, init);
  if (!response.ok) {
    if (response.status === 401) onUnauthorized?.();
    throw await apiError(response, UNKNOWN_ERROR, "An unknown error occurred");
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}
