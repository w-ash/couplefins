import { QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { delay, HttpResponse, http } from "msw";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import type { RecordResponse } from "@/api/generated/model";
import { UndoToastProvider } from "@/components/UndoToast";
import {
  IDS,
  LONG_NOTES,
  projectRecord,
  taskRecord,
} from "@/test/home/record-builders";
import { fakeTextLines } from "@/test/home/text-lines";
import { server } from "@/test/server";
import { createTestQueryClient } from "@/test/test-utils";
import { RecordPanel } from "./RecordPanel";
import { type RecordLink, recordKey } from "./record";
import { RecordWriteProvider } from "./useRecordWrite";

const TASK: RecordLink = { kind: "task", id: IDS.task };
const FIRM: RecordLink = { kind: "party", id: IDS.firm };

/** Serves `records` at the record read; `slow` holds every answer until released. */
function serve(records: RecordResponse[], answer?: () => Promise<Response>) {
  server.use(
    http.get("/api/v1/home/:kind/:id", async ({ params }) => {
      if (answer) return answer();
      const record = records.find((r) => r.id === params.id);
      return record
        ? HttpResponse.json(record)
        : HttpResponse.json(
            { error: { code: "NOT_FOUND", message: "No such record" } },
            { status: 404 },
          );
    }),
    http.get("/api/v1/home/pickers", () => HttpResponse.json({})),
  );
}

function setup({
  link = TASK,
  depth = 0,
  backTitle,
}: {
  link?: RecordLink;
  depth?: number;
  backTitle?: string;
} = {}) {
  const onClose = vi.fn();
  const onOpen = vi.fn();
  const client = createTestQueryClient();
  const tree = (l: RecordLink, d: number) => (
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/home/tasks"]}>
        <UndoToastProvider>
          <main>
            <h1>Tasks</h1>
            <table>
              <tbody>
                <tr aria-current="true">
                  <td>
                    <button type="button">Mark done: Open row</button>
                  </td>
                  <th>
                    <a href="/home/tasks/1">Open row</a>
                  </th>
                </tr>
              </tbody>
            </table>
          </main>
          <RecordWriteProvider>
            <RecordPanel
              link={l}
              depth={d}
              backTitle={backTitle}
              onClose={onClose}
              onOpen={onOpen}
            />
          </RecordWriteProvider>
        </UndoToastProvider>
      </MemoryRouter>
    </QueryClientProvider>
  );
  const { rerender } = render(tree(link, depth));
  return {
    client,
    onClose,
    onOpen,
    /** Shows another record in the same panel, as a click on another row does. */
    show: (l: RecordLink) => rerender(tree(l, depth)),
  };
}

// Every paragraph is 30 lines tall, so every notes folds.
fakeTextLines(() => 30);

const heading = (name: string) =>
  screen.findByRole("heading", { level: 2, name });

describe("RecordPanel", () => {
  it("is a 480 px panel named Details, with no separator and no copy control", async () => {
    serve([taskRecord()]);
    setup();
    await heading(taskRecord().title);
    const panel = screen.getByRole("complementary", { name: "Details" });
    expect(panel).toHaveClass("md:w-120");
    expect(within(panel).queryByRole("separator")).toBeNull();
    expect(within(panel).queryByRole("button", { name: /copy/i })).toBeNull();
  });

  it("puts focus on the title when opened by a key, and leaves it when opened by a pointer", async () => {
    serve([taskRecord()]);
    fireEvent.keyDown(window, { key: "Enter" });
    setup();
    expect(await heading(taskRecord().title)).toHaveFocus();
  });

  it("leaves focus where it was when opened by a pointer", async () => {
    serve([taskRecord()]);
    const row = document.createElement("button");
    document.body.append(row);
    row.focus();
    fireEvent.pointerDown(row);
    setup();
    await heading(taskRecord().title);
    expect(row).toHaveFocus();
    row.remove();
  });

  it("opens a related record with this record's title for its Back", async () => {
    serve([taskRecord()]);
    const { onOpen } = setup();
    await heading(taskRecord().title);
    expect(screen.queryByRole("button", { name: /^Back to/ })).toBeNull();
    fireEvent.click(screen.getAllByRole("link", { name: "Summit Roofing" })[0]);
    expect(onOpen).toHaveBeenCalledWith(FIRM, taskRecord().title);
  });

  it("shows Back from the location state, so it holds after a reload", async () => {
    serve([{ ...taskRecord(), id: IDS.firm, title: "Summit Roofing" }]);
    setup({ link: FIRM, depth: 1, backTitle: taskRecord().title });
    await heading("Summit Roofing");
    expect(
      screen.getByRole("button", { name: `Back to ${taskRecord().title}` }),
    ).toBeVisible();
  });

  it("shows no Back at depth 0, as for another row opened", async () => {
    serve([projectRecord()]);
    setup({
      link: { kind: "project", id: IDS.project },
      backTitle: "Something else",
    });
    await heading(projectRecord().title);
    expect(screen.queryByRole("button", { name: /^Back to/ })).toBeNull();
  });

  it("closes on Escape with focus inside, and focus lands on the open row's title", async () => {
    serve([taskRecord()]);
    const { onClose } = setup();
    await heading(taskRecord().title);
    const rowTitle = screen.getByRole("link", { name: "Open row" });

    // Escape in the table does not close it.
    rowTitle.focus();
    fireEvent.keyDown(rowTitle, { key: "Escape" });
    expect(onClose).not.toHaveBeenCalled();

    const close = screen.getByRole("button", { name: "Close details" });
    close.focus();
    fireEvent.keyDown(close, { key: "Escape" });
    expect(onClose).toHaveBeenCalledOnce();
    expect(rowTitle).toHaveFocus();
  });

  it("keeps the record on screen while it refetches", async () => {
    serve([taskRecord()]);
    const { client } = setup();
    await heading(taskRecord().title);
    let release = () => {};
    serve([], async () => {
      await new Promise<void>((done) => {
        release = done;
      });
      return HttpResponse.json(taskRecord({ title: "Book it soon" }));
    });
    act(() => void client.invalidateQueries());
    await waitFor(() => expect(client.isFetching()).toBeGreaterThan(0));
    expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent(
      taskRecord().title,
    );
    expect(screen.queryByRole("status", { name: "Loading" })).toBeNull();
    release();
    expect(await heading("Book it soon")).toBeVisible();
  });

  it("keeps a record's opened History through its refetch, and starts the next record's closed", async () => {
    const other = taskRecord({ id: IDS.attic, title: "Seal the attic" });
    serve([taskRecord(), other]);
    const { client, show } = setup();
    const title = await heading(taskRecord().title);
    fireEvent.click(screen.getByRole("button", { name: /^History 4/ }));
    const history = screen.getByRole("button", { name: /^History 4/ });
    expect(history).toHaveAttribute("aria-expanded", "true");

    await act(() => client.invalidateQueries());
    expect(screen.getByRole("heading", { level: 2 })).toBe(title);
    expect(history).toHaveAttribute("aria-expanded", "true");

    client.setQueryData(recordKey({ kind: "task", id: IDS.attic }), other);
    show({ kind: "task", id: IDS.attic });
    await heading(other.title);
    expect(screen.getByRole("button", { name: /^History 4/ })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
  });

  it("keeps a record's unfolded notes through its refetch, and folds the next record's", async () => {
    const other = taskRecord({ id: IDS.attic, title: "Seal the attic" });
    const long = taskRecord({ notes: LONG_NOTES });
    serve([long, { ...other, notes: LONG_NOTES }]);
    const { client, show } = setup();
    await heading(long.title);
    fireEvent.click(screen.getByRole("button", { name: "Show more" }));

    await act(() => client.invalidateQueries());
    expect(screen.getByRole("button", { name: "Show less" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );

    client.setQueryData(recordKey({ kind: "task", id: IDS.attic }), {
      ...other,
      notes: LONG_NOTES,
    });
    show({ kind: "task", id: IDS.attic });
    await heading(other.title);
    expect(screen.getByRole("button", { name: "Show more" })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
  });

  it("shows a project's Steps above its Notes, and its other lists after them", async () => {
    serve([projectRecord()]);
    setup({ link: { kind: "project", id: IDS.project } });
    await heading(projectRecord().title);
    const parts = within(screen.getByRole("complementary"))
      .getAllByRole("heading", { level: 3 })
      .map((h) => h.textContent);
    expect(parts).toEqual(["Steps", "Notes", "People and firms", "Places"]);
  });

  it("shows a spinner on the first load only, then Not found for a missing record", async () => {
    serve([], async () => {
      await delay(20);
      return HttpResponse.json(
        { error: { code: "NOT_FOUND", message: "No such task" } },
        { status: 404 },
      );
    });
    setup();
    expect(
      within(screen.getByRole("complementary")).getByRole("status"),
    ).toHaveTextContent("Loading");
    expect(
      await screen.findByRole("heading", { name: "Not found" }),
    ).toBeVisible();
  });

  it("shows the server's error with Try again", async () => {
    serve([], async () =>
      HttpResponse.json(
        { error: { code: "BAD", message: "The record read failed" } },
        { status: 400 },
      ),
    );
    setup();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The record read failed",
    );
    expect(screen.getByRole("button", { name: "Try again" })).toBeVisible();
  });

  it("shows one action button and the rest in More, a menu of the server's order", async () => {
    serve([taskRecord()]);
    setup();
    await heading(taskRecord().title);
    const panel = screen.getByRole("complementary");
    expect(
      within(panel).getByRole("button", { name: "Chased today" }),
    ).toBeVisible();
    const more = within(panel).getByRole("button", {
      name: `More: ${taskRecord().title}`,
    });
    expect(more).toHaveAttribute("aria-haspopup", "menu");
    fireEvent.click(more);
    const menu = await screen.findByRole("menu");
    expect(
      within(menu)
        .getAllByRole("menuitem")
        .map((item) => item.textContent),
    ).toEqual(["Change", "Dates", "Comes after and places"]);
  });

  it("shows a proposal's Yes and No as its one answer pair", async () => {
    const proposed = taskRecord({
      actions: [
        { key: "yes", label: "Yes", primary: true },
        { key: "no", label: "No" },
      ],
    });
    serve([proposed]);
    setup();
    await heading(proposed.title);
    expect(screen.getByRole("button", { name: "Yes" })).toBeVisible();
    expect(screen.getByRole("button", { name: "No" })).toBeVisible();
    expect(screen.queryByRole("button", { name: /^More/ })).toBeNull();
  });

  it("shows the actions as the read sends them", async () => {
    const done = taskRecord({
      done: true,
      actions: [
        { key: "reopen", label: "Reopen" },
        { key: "change", label: "Change" },
      ],
    });
    serve([done]);
    setup();
    await heading(done.title);
    fireEvent.click(screen.getByRole("button", { name: /^More/ }));
    expect(
      within(await screen.findByRole("menu"))
        .getAllByRole("menuitem")
        .map((item) => item.textContent),
    ).toEqual(["Reopen", "Change"]);
  });

  it("never offers the circle for a record the read sends no toggle for", async () => {
    const task = taskRecord({ toggle: null });
    serve([task]);
    setup();
    await heading(task.title);
    expect(
      screen.queryByRole("button", { name: `Mark done: ${task.title}` }),
    ).toBeNull();
  });

  it("links a field's record, and shows a dash for an empty field", async () => {
    serve([
      taskRecord({
        fields: taskRecord().fields.map((f) =>
          f.key === "due" ? { ...f, cell: { editable: true } } : f,
        ),
      }),
    ]);
    setup();
    await heading(taskRecord().title);
    const project = within(
      screen.getByText("Project").nextElementSibling as HTMLElement,
    ).getByRole("link", { name: "Roof" });
    expect(project).toHaveAttribute("href", `/home/projects/${IDS.project}`);
    expect(project).toHaveClass("underline", "decoration-muted-foreground/80");
    const due = screen.getByText("Due").nextElementSibling;
    expect(due).toHaveTextContent("—");
  });

  it("lets another record's circle write while the last record's write is still sent", async () => {
    const other = taskRecord({ id: IDS.attic, title: "Seal the attic" });
    serve([taskRecord(), other]);
    const sent: string[] = [];
    server.use(
      http.patch("/api/v1/home/items/:id", async ({ params }) => {
        sent.push(String(params.id));
        // The first record's write is never answered.
        if (params.id === IDS.task) await delay("infinite");
        return HttpResponse.json({ id: params.id, change_id: "change-1" });
      }),
    );
    const { client, show } = setup();
    await heading(taskRecord().title);
    fireEvent.click(
      screen.getByRole("button", { name: `Mark done: ${taskRecord().title}` }),
    );
    await waitFor(() => expect(sent).toEqual([IDS.task]));
    // The other record is in the cache, so it shows at once in the same body.
    const link: RecordLink = { kind: "task", id: IDS.attic };
    client.setQueryData(recordKey(link), other);
    show(link);
    await heading(other.title);
    fireEvent.click(
      screen.getByRole("button", { name: `Mark done: ${other.title}` }),
    );
    await waitFor(() => expect(sent).toEqual([IDS.task, IDS.attic]));
  });
});
