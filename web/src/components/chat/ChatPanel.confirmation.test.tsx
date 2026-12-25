import { act, fireEvent } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useChatStore } from "@/lib/chat";
import { renderWithProviders, screen } from "@/test/test-utils";
import { ChatPanel } from "./ChatPanel";

// The real panel, store and stream reader; only fetch is a stub.
const ACTION = "11111111-1111-4111-8111-111111111111";
const encoder = new TextEncoder();

/** The request on its way: its body, and the ways to answer it. */
let request: {
  body: { messages: { content: string }[]; confirmation?: unknown };
  answer: (response: Response) => void;
  fail: () => void;
};
/** The open reply's stream. */
let reply: ReadableStreamDefaultController<Uint8Array>;
let sent = 0;

const settle = () => act(() => new Promise<void>((r) => setTimeout(r, 10)));

/** Answers the request with a reply that stays open. */
async function accept() {
  request.answer(
    new Response(
      new ReadableStream<Uint8Array>({
        start: (controller) => {
          reply = controller;
        },
      }),
    ),
  );
  await settle();
}

async function stream(...events: Record<string, unknown>[]) {
  for (const event of events) {
    reply.enqueue(encoder.encode(`data: ${JSON.stringify(event)}\n\n`));
  }
  await settle();
}

async function refuse(status: number, message: string) {
  request.answer(
    Response.json({ error: { code: "REFUSED", message } }, { status }),
  );
  await settle();
}

const button = (name: string | RegExp) =>
  screen.queryByRole("button", { name });
const press = (name: string | RegExp) =>
  fireEvent.click(screen.getByRole("button", { name }));

async function stop() {
  press(/stop generating/i);
  await settle();
}

const UNKNOWN = /not known if this was saved/i;

beforeEach(() => {
  sent = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(
      (_url: string, init: RequestInit) =>
        new Promise<Response>((resolve, reject) => {
          sent += 1;
          request = {
            body: JSON.parse(String(init.body)),
            answer: resolve,
            fail: () => reject(new TypeError("Failed to fetch")),
          };
          init.signal?.addEventListener("abort", () =>
            reject(new DOMException("Aborted", "AbortError")),
          );
        }),
    ),
  );
  useChatStore.setState({
    messages: [
      { id: "ask", role: "user", content: "Lock March" },
      {
        id: "proposal",
        role: "assistant",
        content: "Confirm to lock March.",
        toolCalls: [
          {
            id: "tool",
            name: "finalize_period",
            kind: "write",
            result: {
              status: "pending_confirmation",
              action_id: ACTION,
              description: "Lock March 2026",
              details: { month: 3, year: 2026 },
            },
          },
        ],
      },
    ],
    isStreaming: false,
    abortController: null,
    confirmationStates: {},
  });
  renderWithProviders(<ChatPanel />);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Confirm", () => {
  it("shows Updated once the server accepts it, and the chat goes on", async () => {
    press("Confirm");
    expect(request.body.confirmation).toEqual({
      action_id: ACTION,
      approved: true,
    });
    expect(button(/confirming/i)).toBeDisabled();

    await accept();
    expect(screen.getByText("Updated")).toBeInTheDocument();
    await stream({ type: "token", text: "March is locked." }, { type: "done" });

    expect(screen.getByText("Updated")).toBeInTheDocument();
    expect(screen.getByText("March is locked.")).toBeInTheDocument();
    expect(useChatStore.getState().messages.at(-1)?.error).toBeUndefined();

    const box = screen.getByPlaceholderText(/ask about/i);
    fireEvent.change(box, { target: { value: "And April?" } });
    fireEvent.keyDown(box, { key: "Enter" });
    expect(sent).toBe(2);
    expect(request.body.messages.at(-1)?.content).toBe("And April?");
  });

  it("stays Updated when the reply fails after the change is saved", async () => {
    press("Confirm");
    await accept();
    await stream({ type: "error", code: "X", message: "The model failed" });
    expect(screen.getByText("Updated")).toBeInTheDocument();
    expect(screen.getByText("The model failed")).toBeInTheDocument();
  });

  it("offers the buttons again with the reason when it is refused", async () => {
    press("Confirm");
    await refuse(409, "March is already locked");
    expect(button("Confirm")).toBeEnabled();
    expect(screen.getByText("March is already locked")).toBeInTheDocument();
  });

  it("says the outcome is not known when the server fails", async () => {
    press("Confirm");
    await refuse(500, "An internal error occurred");
    expect(screen.getByText(UNKNOWN)).toBeInTheDocument();
    expect(button("Confirm")).toBeNull();
  });

  it("says the outcome is not known when the connection drops, with no spinner left", async () => {
    press("Confirm");
    request.fail();
    await settle();
    expect(screen.getByText(UNKNOWN)).toBeInTheDocument();
    expect(screen.getByText(/could not reach the server/i)).toBeInTheDocument();
    expect(button(/stop generating/i)).toBeNull();
  });

  it("stopped before an answer, says the outcome is not known", async () => {
    press("Confirm");
    await stop();
    expect(screen.getByText(UNKNOWN)).toBeInTheDocument();
    expect(screen.queryByText("Updated")).toBeNull();
  });

  it("stopped during the reply, stays Updated", async () => {
    press("Confirm");
    await accept();
    await stream({ type: "token", text: "March" });
    await stop();
    expect(screen.getByText("Updated")).toBeInTheDocument();
  });
});

describe("Cancel", () => {
  it("shows Cancelled only once the server accepts it", async () => {
    press("Cancel");
    expect(request.body.confirmation).toEqual({
      action_id: ACTION,
      approved: false,
    });
    expect(screen.queryByText("Cancelled")).toBeNull();
    expect(button(/cancelling/i)).toBeDisabled();
    expect(button("Confirm")).toBeDisabled();

    await accept();
    expect(screen.getByText("Cancelled")).toBeInTheDocument();
  });

  it.each([
    ["is refused", () => refuse(429, "Rate limit exceeded")],
    ["fails on the server", () => refuse(500, "An internal error occurred")],
    [
      "does not reach the server",
      async () => {
        request.fail();
        await settle();
      },
    ],
    ["is stopped", stop],
  ])("offers the buttons again when it %s", async (_, end) => {
    press("Cancel");
    await end();
    expect(button("Confirm")).toBeEnabled();
    expect(button("Cancel")).toBeEnabled();
    expect(screen.queryByText("Cancelled")).toBeNull();
  });
});
