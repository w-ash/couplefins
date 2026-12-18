import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ALL_ENTITIES } from "@/lib/query-keys";

class FakeEventSource {
  static instances: FakeEventSource[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;
  onerror: (() => void) | null = null;
  closed = false;
  url: string;
  constructor(url: string) {
    this.url = url;
    FakeEventSource.instances.push(this);
  }
  close() {
    this.closed = true;
  }
}

describe("event-source", () => {
  beforeEach(() => {
    vi.resetModules();
    FakeEventSource.instances = [];
    vi.stubGlobal("EventSource", FakeEventSource);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("passes on a message, and tells every entity changed on a reconnect but not the first open", async () => {
    const { subscribe } = await import("./event-source");
    const heard: Record<string, unknown>[] = [];
    subscribe((data) => heard.push(data));
    const [source] = FakeEventSource.instances;

    source.onopen?.();
    expect(heard).toEqual([]);

    source.onmessage?.({ data: '{"entity":"home"}' } as MessageEvent);
    expect(heard).toEqual([{ entity: "home" }]);

    heard.length = 0;
    source.onopen?.();
    expect(heard.map((d) => d.entity)).toEqual([...ALL_ENTITIES]);
    expect(heard.at(-1)).toEqual({ entity: "home", kinds: [], ids: [] });
  });
});
