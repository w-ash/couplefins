import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";
import { UndoToastProvider } from "@/components/UndoToast";
import { W } from "@/lib/home-words";
import { type Undoable, useUndoableWrite } from "./useUndoableWrite";

function Writer({
  write,
  onEnd,
}: {
  write: (title: string) => Promise<Undoable>;
  onEnd?: (saved: boolean) => void;
}) {
  const { run, sending } = useUndoableWrite<string>({
    write,
    words: W["toast.done"],
    subject: (title) => title,
    key: (title) => title,
  });
  return (
    <>
      <button
        type="button"
        aria-busy={sending.includes("Pour the pad")}
        onClick={() =>
          void run("Pour the pad").then((sent) => onEnd?.(sent.saved))
        }
      >
        Done
      </button>
      <button type="button" onClick={() => void run("Seal the attic")}>
        Done other
      </button>
    </>
  );
}

function setup(
  write: (title: string) => Promise<Undoable>,
  onEnd?: (saved: boolean) => void,
) {
  const client = new QueryClient();
  const refetch = vi.spyOn(client, "invalidateQueries");
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/home/tasks"]}>
        <UndoToastProvider>
          <Writer write={write} onEnd={onEnd} />
        </UndoToastProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return { refetch, status: screen.getByRole("status") };
}

const run = () =>
  act(async () => {
    fireEvent.click(screen.getByRole("button", { name: "Done" }));
  });
const undo = () =>
  act(async () => {
    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
  });

describe("useUndoableWrite", () => {
  it("shows the control pending while the write is sent, then refetches and shows the words", async () => {
    let finish: (value: Undoable) => void = () => {};
    const { refetch, status } = setup(
      () => new Promise<Undoable>((done) => (finish = done)),
    );
    await run();
    expect(screen.getByRole("button", { name: "Done" })).toHaveAttribute(
      "aria-busy",
      "true",
    );
    expect(refetch).not.toHaveBeenCalled();
    await act(async () => finish({ undo: async () => ({ undone: true }) }));
    expect(refetch).toHaveBeenCalledOnce();
    expect(status).toHaveTextContent("Pour the pad: done");
    expect(screen.getByRole("button", { name: "Undo" })).toBeVisible();
  });

  it("shows the toast and ends pending only once the refetch has landed", async () => {
    const events: string[] = [];
    let saved: (value: Undoable) => void = () => {};
    let landed: () => void = () => {};
    const { refetch, status } = setup(
      () => new Promise<Undoable>((done) => (saved = done)),
    );
    refetch.mockImplementation(() => {
      events.push("refetch sent");
      return new Promise<void>((done) => {
        landed = () => {
          events.push("refetch landed");
          done();
        };
      });
    });
    const button = screen.getByRole("button", { name: "Done" });
    await run();
    await act(async () => {
      events.push("write saved");
      saved({ undo: async () => ({ undone: true }) });
    });
    expect(status).toBeEmptyDOMElement();
    expect(button).toHaveAttribute("aria-busy", "true");

    await act(async () => landed());
    events.push(`toast: ${status.textContent}`);
    expect(button).toHaveAttribute("aria-busy", "false");
    expect(events).toEqual([
      "write saved",
      "refetch sent",
      "refetch landed",
      expect.stringMatching(/^toast: Pour the pad: done/),
    ]);
  });

  it("shows an undo's words only once its refetch has landed", async () => {
    let landed: () => void = () => {};
    const { refetch, status } = setup(async () => ({
      undo: async () => ({ undone: true }),
    }));
    await run();
    refetch.mockImplementation(
      () => new Promise<void>((done) => (landed = done)),
    );
    await undo();
    expect(status).toHaveTextContent("Pour the pad: done");
    await act(async () => landed());
    expect(status).toHaveTextContent("Pour the pad: undone");
  });

  it("holds the value among those being sent while it is undone", async () => {
    let finish: () => void = () => {};
    setup(async () => ({
      undo: () =>
        new Promise((done) => {
          finish = () => done({ undone: true });
        }),
    }));
    const button = screen.getByRole("button", { name: "Done" });
    await run();
    expect(button).toHaveAttribute("aria-busy", "false");
    await undo();
    expect(button).toHaveAttribute("aria-busy", "true");
    await act(async () => finish());
    expect(button).toHaveAttribute("aria-busy", "false");
  });

  it("sends one write for two presses while the first is sent", async () => {
    let sent = 0;
    let finish: (value: Undoable) => void = () => {};
    setup(() => {
      sent += 1;
      return new Promise<Undoable>((done) => (finish = done));
    });
    await run();
    await run();
    await act(async () => finish({}));
    expect(sent).toBe(1);
  });

  it("sends a write for another record while the first is sent", async () => {
    const sent: string[] = [];
    setup((title) => {
      sent.push(title);
      return new Promise<Undoable>(() => {});
    });
    await run();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Done other" }));
    });
    await run();
    expect(sent).toEqual(["Pour the pad", "Seal the attic"]);
  });

  it("answers whether the write was saved", async () => {
    const answers: boolean[] = [];
    let refuse = false;
    setup(
      async () => {
        if (refuse) throw new ApiError(422, "REFUSED", "No");
        return {};
      },
      (saved) => answers.push(saved),
    );
    await run();
    await waitFor(() => expect(answers).toEqual([true]));
    refuse = true;
    await run();
    await waitFor(() => expect(answers).toEqual([true, false]));
  });

  it("a write that begins closes the toast, and one that ends under a later one shows no Undo", async () => {
    const finish: Record<string, () => void> = {};
    const { status } = setup(
      (title) =>
        new Promise<Undoable>((done) => {
          finish[title] = () => done({ undo: async () => ({ undone: true }) });
        }),
    );
    const other = () =>
      act(async () => {
        fireEvent.click(screen.getByRole("button", { name: "Done other" }));
      });
    await run();
    await act(async () => finish["Pour the pad"]());
    expect(status).toHaveTextContent("Pour the pad: done");
    await run();
    expect(status).toBeEmptyDOMElement();
    await other();
    await act(async () => finish["Pour the pad"]());
    expect(status).toHaveTextContent("Pour the pad: done");
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
    await act(async () => finish["Seal the attic"]());
    expect(status).toHaveTextContent("Seal the attic: done");
    expect(screen.getByRole("button", { name: "Undo" })).toBeVisible();
  });

  it("a write that ends after a later one's toast says nothing if saved, and its refusal if not", async () => {
    for (const refused of [false, true]) {
      const finish: Record<string, () => void> = {};
      const { status } = setup(
        (title) =>
          new Promise<Undoable>((done, fail) => {
            finish[title] = () =>
              refused && title === "Pour the pad"
                ? fail(new ApiError(422, "REFUSED", "Not yet"))
                : done({ undo: async () => ({ undone: true }) });
          }),
      );
      await run();
      await act(async () => {
        fireEvent.click(screen.getByRole("button", { name: "Done other" }));
      });
      await act(async () => finish["Seal the attic"]());
      expect(status).toHaveTextContent("Seal the attic: done");
      await act(async () => finish["Pour the pad"]());
      expect(status).toHaveTextContent(
        refused ? "Pour the pad: Not yet" : "Seal the attic: done",
      );
      expect(screen.queryAllByRole("button", { name: "Undo" })).toHaveLength(
        refused ? 0 : 1,
      );
      cleanup();
    }
  });

  it("an undo that did not undo says so, though a write begun since closed its toast", async () => {
    for (const [undone, words] of [
      [true, null],
      [false, "Pour the pad: changed since, not undone"],
      ["failed", "Pour the pad: not undone"],
    ] as const) {
      let answer: () => void = () => {};
      let writes = 0;
      const { status } = setup(async () => {
        writes += 1;
        if (writes > 1) return new Promise<Undoable>(() => {});
        return {
          undo: () =>
            new Promise((done, fail) => {
              answer = () =>
                undone === "failed"
                  ? fail(new ApiError(500, "SERVER", "Down"))
                  : done({ undone });
            }),
        };
      });
      await run();
      await undo();
      await act(async () => {
        fireEvent.click(screen.getByRole("button", { name: "Done other" }));
      });
      expect(status).toBeEmptyDOMElement();
      await act(async () => answer());
      if (words) expect(status).toHaveTextContent(words);
      else expect(status).toBeEmptyDOMElement();
      cleanup();
    }
  });

  it("refetches on a refusal and shows the server's words with no Undo", async () => {
    const { refetch, status } = setup(async () => {
      throw new ApiError(422, "REFUSED", "Its steps are not done yet");
    });
    await run();
    expect(refetch).toHaveBeenCalledOnce();
    expect(status).toHaveTextContent(
      "Pour the pad: Its steps are not done yet",
    );
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
  });

  it("sends one undo for two presses, then refetches", async () => {
    let undone = 0;
    let finish: () => void = () => {};
    const { refetch } = setup(async () => ({
      undo: () => {
        undone += 1;
        return new Promise((done) => {
          finish = () => done({ undone: true });
        });
      },
    }));
    await run();
    await undo();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    });
    await act(async () => finish());
    expect(undone).toBe(1);
    expect(refetch).toHaveBeenCalledTimes(2);
  });

  it("says not saved when a refusal carries no words of the server's", async () => {
    const { status } = setup(async () => {
      throw new ApiError(500, "SERVER", "Down");
    });
    await run();
    expect(status).toHaveTextContent("Pour the pad: not saved");
  });

  it("shows no toast when the write changed nothing", async () => {
    const { status } = setup(async () => ({}));
    await run();
    expect(status).toBeEmptyDOMElement();
  });

  it("shows a reply's own words with no Undo", async () => {
    const { status } = setup(async () => ({ words: "Pour the pad: undone" }));
    await run();
    expect(status).toHaveTextContent("Pour the pad: undone");
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
  });

  it("says undone when the undo ran", async () => {
    const { status } = setup(async () => ({
      undo: async () => ({ undone: true }),
    }));
    await run();
    await undo();
    expect(status).toHaveTextContent("Pour the pad: undone");
  });

  it("says changed since when the undo found a later change, or a 409", async () => {
    const { status } = setup(async () => ({
      undo: async () => ({ undone: false }),
    }));
    await run();
    await undo();
    expect(status).toHaveTextContent("Pour the pad: changed since, not undone");
  });

  it("says changed since when the undo is refused with a 409", async () => {
    const { status } = setup(async () => ({
      undo: async () => {
        throw new ApiError(409, "CONFLICT", "Changed");
      },
    }));
    await run();
    await undo();
    expect(status).toHaveTextContent("Pour the pad: changed since, not undone");
  });

  it("offers Try again when the undo fails", async () => {
    const { status } = setup(async () => ({
      undo: async () => {
        throw new ApiError(400, "BAD", "The undo route refused");
      },
    }));
    await run();
    await undo();
    expect(status).toHaveTextContent("Pour the pad: The undo route refused");
    expect(screen.getByRole("button", { name: "Try again" })).toBeVisible();
  });

  it("a second write's toast replaces the first", async () => {
    let n = 0;
    const { status } = setup(async () => {
      n += 1;
      return { undo: async () => ({ undone: true }) };
    });
    await run();
    await run();
    expect(n).toBe(2);
    expect(status.textContent).toMatch(/^Pour the pad: done/);
    expect(screen.getAllByRole("button", { name: "Undo" })).toHaveLength(1);
  });
});
