import { ALL_ENTITIES } from "@/lib/query-keys";

type EventHandler = (data: Record<string, unknown>) => void;

const listeners = new Set<EventHandler>();
let es: EventSource | null = null;
let opened = false;

function ensureConnection(): void {
  if (es || typeof EventSource === "undefined") return;
  es = new EventSource("/api/v1/events");

  // Events sent while the stream was down are lost: after a reconnect, tell every
  // listener that every entity changed, home with no kinds so it refetches everything.
  es.onopen = () => {
    if (opened) {
      for (const entity of ALL_ENTITIES) {
        for (const handler of listeners)
          handler({ entity, kinds: [], ids: [] });
      }
    }
    opened = true;
  };

  es.onmessage = (event: MessageEvent) => {
    try {
      const data = JSON.parse(event.data as string) as Record<string, unknown>;
      for (const handler of listeners) {
        handler(data);
      }
    } catch {
      // Ignore malformed events
    }
  };

  es.onerror = () => {
    // EventSource auto-reconnects; nothing to do
  };
}

function maybeClose(): void {
  if (listeners.size === 0 && es) {
    es.close();
    es = null;
    opened = false;
  }
}

/** Subscribe to all SSE events. Returns an unsubscribe function. */
export function subscribe(handler: EventHandler): () => void {
  listeners.add(handler);
  ensureConnection();
  return () => {
    listeners.delete(handler);
    maybeClose();
  };
}

if (import.meta.hot) {
  import.meta.hot.dispose(() => {
    if (es) {
      es.close();
      es = null;
    }
    opened = false;
    listeners.clear();
  });
}
