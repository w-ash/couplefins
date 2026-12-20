import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { CellOut } from "@/api/generated/model";
import { renderCell } from "@/components/home/table/cells";
import {
  BARE,
  doerCell,
  firmDueCell,
  IDS,
  itemFields,
  ownDateCell,
  type PartyValues,
  partyCells,
  partyId,
  placeCells,
  projectCell,
  projectId,
  statusCell,
  targetCell,
  textPicker,
} from "@/test/home/items";
import { ListProviders } from "@/test/home/ListProviders";
import { pickersRead } from "@/test/home/record-builders";
import { server } from "@/test/server";
import { TitleEditor } from "./Editor";

const TASK = { id: IDS.task, title: "Book a start date" };

interface Sent {
  method: string;
  path: string;
  body: Record<string, unknown>;
}

/**
 * Each cell of `cells` in a record's field, by its label, over a server that keeps what
 * it is sent: a write is answered once `hold` settles, and refused with `refuse`.
 */
function setup(
  cells: Record<string, CellOut>,
  { hold, refuse }: { hold?: Promise<void>; refuse?: string } = {},
) {
  const sent: Sent[] = [];
  server.use(
    http.get("/api/v1/home/pickers", () => HttpResponse.json(pickersRead())),
    http.all("/api/v1/home/*", async ({ request }) => {
      const path = new URL(request.url).pathname.replace("/api/v1/home", "");
      const text = await request.text();
      sent.push({
        method: request.method,
        path,
        body: text ? JSON.parse(text) : {},
      });
      await hold;
      if (refuse) {
        return HttpResponse.json(
          { error: { code: "VALIDATION_ERROR", message: refuse } },
          { status: 422 },
        );
      }
      return path.endsWith("/undo")
        ? HttpResponse.json({ undone: true })
        : HttpResponse.json({ id: IDS.task, change_id: `c${sent.length}` });
    }),
  );
  const view = (shown: Record<string, CellOut>) => (
    <ListProviders url="/home/tasks">
      <h1>Tasks</h1>
      {Object.entries(shown).map(([label, cell]) => (
        <div key={label}>
          {renderCell(cell, null, "field", { kind: "text", label }, TASK)}
        </div>
      ))}
      <TitleEditor
        record={{ ...TASK, title_picker: textPicker("title") }}
        className="text-xl"
      >
        <h2>{TASK.title}</h2>
      </TitleEditor>
    </ListProviders>
  );
  const { rerender } = render(view(cells));
  return {
    sent,
    user: userEvent.setup(),
    show: (next: Record<string, CellOut>) => rerender(view(next)),
  };
}

/** Part of, for the place with this id. */
const placePartOf = (id: string) =>
  placeCells(
    { name: "Roof", other_names: [], part_of_id: null, area_key: null },
    id,
  ).part_of;
const button = (label: string) =>
  screen.getByRole("button", { name: `Change ${label}: ${TASK.title}` });
const part = (name: string) => screen.getByRole("textbox", { name });
const toast = () =>
  screen.getAllByRole("status").find((el) => el.tagName === "P") as Element;
const day = (date: string) =>
  within(
    document.querySelector(`[data-day="${date}"]`) as HTMLElement,
  ).getByRole("button");

describe("Editor", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("offers none of the records its picker leaves out", async () => {
    const { user } = setup({ "Part of": placePartOf(IDS.place) });
    await user.click(button("Part of"));
    expect(
      await screen.findByRole("option", { name: /^Whole house/ }),
    ).toBeVisible();
    expect(screen.queryByRole("option", { name: /^Roof/ })).toBeNull();
    expect(screen.queryByRole("option", { name: /^Attic/ })).toBeNull();
  });

  it("a party's and a place's write go to their own routes, with names as a list", async () => {
    const firm: PartyValues = {
      name: TASK.title,
      kind: "firm",
      trade: null,
      other_names: ["Oak"],
      member_of_id: null,
      reach_by_id: null,
      referred_by_id: null,
      license: null,
      person_id: null,
    };
    const names = partyCells(firm, IDS.firm).other_names;
    const { sent, user } = setup({
      "Other names": names,
      Area: placeCells(
        {
          name: TASK.title,
          other_names: [],
          part_of_id: null,
          area_key: "exterior",
        },
        IDS.place,
      ).area,
    });
    const field = (label: string) => part(`Change ${label}: ${TASK.title}`);
    await user.type(field("Other names"), ", Inc.; OF {Enter}");
    await waitFor(() => expect(toast()).toHaveTextContent("Other names saved"));
    await user.clear(field("Area"));
    await user.keyboard("{Enter}");
    await waitFor(() => expect(toast()).toHaveTextContent("Area cleared"));
    const why = "Changed on the Home page";
    expect(sent).toEqual([
      {
        method: "PATCH",
        path: `/parties/${TASK.id}`,
        body: { changes: { other_names: ["Oak, Inc.", "OF"] }, why },
      },
      {
        method: "PATCH",
        path: `/places/${TASK.id}`,
        body: { changes: { area_key: null }, why },
      },
    ]);
  });

  it("a pick sends the write the cell names", async () => {
    const { sent, user } = setup({
      Status: statusCell("task", "open", ["Ready", "primary"]),
      Who: doerCell(partyId("Alice")),
      Project: projectCell("Roof"),
    });
    await user.click(button("Status"));
    expect(
      screen.getByRole("menuitemradio", { name: "Ready" }),
    ).toHaveAttribute("aria-checked", "true");
    await user.click(screen.getByRole("menuitemradio", { name: "On hold" }));
    await waitFor(() =>
      expect(toast()).toHaveTextContent(`${TASK.title}: On hold`),
    );
    expect(button("Status")).toHaveFocus();

    await user.click(button("Who"));
    await user.click(await screen.findByRole("option", { name: /Oak Fence/ }));
    await waitFor(() => expect(toast()).toHaveTextContent("Oak Fence Co"));

    await user.click(button("Project"));
    await user.type(screen.getByRole("combobox"), "kit{Enter}");
    await waitFor(() => expect(toast()).toHaveTextContent("Kitchen"));
    expect(sent).toEqual([
      {
        method: "PATCH",
        path: `/items/${IDS.task}`,
        body: {
          changes: { status: "on_hold" },
          expect: { status: "open" },
          why: "Changed on the Home page",
        },
      },
      {
        method: "PATCH",
        path: `/items/${IDS.task}`,
        body: {
          changes: { doer_party_id: partyId("Oak Fence Co") },
          expect: { doer_party_id: partyId("Alice") },
          why: "Changed on the Home page",
        },
      },
      {
        method: "POST",
        path: `/items/${IDS.task}/reorder`,
        body: { group: { kind: "step", parent_id: projectId("Kitchen") } },
      },
    ]);
  });

  it("the choice there is now sends nothing", async () => {
    const { sent, user } = setup({
      Status: statusCell("task", "open", ["Ready", "primary"]),
      Who: doerCell(null),
    });
    await user.click(button("Status"));
    await user.click(screen.getByRole("menuitemradio", { name: "Ready" }));
    await user.click(button("Who"));
    const none = await screen.findByRole("option", { name: "No one" });
    expect(none).toHaveAttribute("aria-selected", "true");
    await user.click(none);
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(sent).toEqual([]);
  });

  it("a day click saves when nothing else is asked", async () => {
    const { sent, user } = setup({ Target: targetCell(BARE) });
    await user.click(button("Target"));
    await user.type(part("Target"), "2026-12-01");
    await user.click(day("2026-12-22"));
    await waitFor(() =>
      expect(toast()).toHaveTextContent(`${TASK.title}: Dec 22`),
    );
    expect(screen.queryByRole("grid")).toBeNull();
    expect(sent.map((s) => s.body.changes)).toEqual([{ target: "2026-12-22" }]);
  });

  it("Enter goes to the first empty part", async () => {
    const { sent, user } = setup({ Due: ownDateCell(BARE, "finish") });
    await user.click(button("Due"));
    const due = part("Due");
    await user.keyboard("{Enter}");
    expect(screen.queryByRole("grid")).toBeNull();

    await user.click(button("Due"));
    await user.type(part("Due"), "2026-12-{Enter}");
    expect(part("Due")).toHaveFocus();
    expect(screen.getByRole("alert")).toHaveTextContent("Use Dec 22 or 12/22");
    expect(part("Due")).toBeInvalid();
    await user.type(part("Due"), "22{Enter}");
    expect(part("Source")).toHaveFocus();
    expect(screen.queryByRole("textbox", { name: /^Why/ })).toBeNull();
    await user.keyboard("A call{Enter}");
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(due).not.toBeInTheDocument();
    expect(sent[0]).toEqual({
      method: "PUT",
      path: `/items/${IDS.task}/dates/finish`,
      body: {
        value: "2026-12-22",
        source: "A call",
        why: "Changed on the Home page",
        expect: null,
      },
    });
  });

  it("leaving a complete date saves it, and Escape does not", async () => {
    const { sent, user } = setup({
      Target: targetCell({ ...BARE, target: "2026-12-19" }),
    });
    const why = "The crew asked";
    for (const key of ["Escape", "Tab"] as const) {
      await user.click(button("Target"));
      // Typing replaces the date, selected as it opens.
      await user.keyboard("12/22/2026");
      await user.type(part("Why (needed)"), why);
      await user.keyboard(`{${key}}`);
      expect(screen.queryByRole("grid")).toBeNull();
      if (key === "Escape") {
        expect(sent).toEqual([]);
        expect(toast()).toBeEmptyDOMElement();
        expect(button("Target")).toHaveFocus();
      }
    }
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0].body).toEqual({
      changes: { target: "2026-12-22" },
      expect: { target: "2026-12-19" },
      why,
    });
  });

  it("leaving a date with parts missing saves nothing, and says which", async () => {
    const set = { ...BARE, target: "2026-12-19" };
    const { sent, user } = setup({
      Target: targetCell(set),
      Due: ownDateCell(
        { ...BARE, dates: { finish: { value: "2026-12-19", source: "" } } },
        "finish",
      ),
      "Firm due": firmDueCell(BARE),
    });
    const leave = () => user.click(screen.getByRole("heading", { level: 1 }));
    const says = (words: string) =>
      expect(toast()).toHaveTextContent(`${TASK.title}: ${words}`);
    await user.click(button("Target"));
    await user.click(screen.getByRole("button", { name: "Clear" }));
    expect(part("Why (needed)")).toHaveFocus();
    await leave();
    expect(screen.queryByRole("grid")).toBeNull();
    says("Target not saved: Why missing");

    await user.click(button("Due"));
    await user.click(day("2026-12-22"));
    await leave();
    says("Due not saved: Source and Why missing");

    await user.click(button("Target"));
    await user.keyboard("2026-12-");
    await leave();
    says('Target not saved: "2026-12-" is not a date');

    await user.click(button("Firm due"));
    await user.keyboard("Jan 5{Enter}");
    expect(screen.getByRole("combobox")).toHaveFocus();
    await leave();
    says("Firm due not saved: Set by missing");
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
    expect(sent).toEqual([]);
  });

  it("leaving a date with no day picked or typed says nothing", async () => {
    const { sent, user } = setup({ Due: ownDateCell(BARE, "finish") });
    for (const words of ["", "Email"]) {
      await user.click(button("Due"));
      if (words) await user.type(part("Source"), words);
      await user.click(screen.getByRole("heading", { level: 1 }));
      expect(screen.queryByRole("grid")).toBeNull();
      expect(toast()).toBeEmptyDOMElement();
    }
    expect(sent).toEqual([]);
  });

  it("a day typed with no year is the last one where the date has passed, and the toast names another year", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: new Date(2026, 11, 17) });
    const waiting = {
      ...BARE,
      waiting_on_party_id: IDS.firm,
      asked_on: "2026-12-02",
    };
    const asked = itemFields("task", waiting).find((f) => f.key === "asked_on");
    const { sent, user } = setup({
      Asked: asked?.cell ?? {},
      Target: targetCell(BARE),
    });
    await user.click(button("Asked"));
    await user.keyboard("Dec 9");
    await user.type(part("Why (needed)"), "They told me{Enter}");
    await waitFor(() =>
      expect(toast()).toHaveTextContent(`${TASK.title}: Dec 9`),
    );
    expect(sent[0].body).toMatchObject({ changes: { asked_on: "2026-12-09" } });
    expect(toast()).not.toHaveTextContent("2026");

    await user.click(button("Target"));
    await user.keyboard("Dec 9{Enter}");
    await waitFor(() =>
      expect(toast()).toHaveTextContent(`${TASK.title}: Dec 9, 2027`),
    );
    expect(sent[1].body).toMatchObject({ changes: { target: "2027-12-09" } });
  });

  it("a source stored with a space at its end is no change of the date", async () => {
    const { sent, user } = setup({
      Due: ownDateCell(
        {
          ...BARE,
          dates: { finish: { value: "2026-12-19", source: "Plan " } },
        },
        "finish",
      ),
    });
    await user.click(button("Due"));
    await user.click(screen.getByRole("heading", { level: 1 }));
    expect(screen.queryByRole("grid")).toBeNull();
    expect(toast()).toBeEmptyDOMElement();
    expect(sent).toEqual([]);
  });

  it("a date that goes away with its row saves when whole, says so when not, and is silent after Escape", async () => {
    const cells = {
      Target: targetCell({ ...BARE, target: "2026-12-19" }),
    };
    const { sent, user, show } = setup(cells);
    await user.click(button("Target"));
    await user.keyboard("Dec 22, 2026");
    show({});
    await waitFor(() =>
      expect(toast()).toHaveTextContent("Target not saved: Why missing"),
    );
    show(cells);
    await user.click(button("Target"));
    await user.keyboard("{Escape}");
    await user.click(button("Target"));
    await user.keyboard("Dec 22, 2026");
    await user.type(part("Why (needed)"), "They called");
    show({});
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0].body).toMatchObject({ changes: { target: "2026-12-22" } });
  });

  it("a first wait sends the day it was asked with it", async () => {
    const waits = itemFields("task", { ...BARE, project: "Roof" }).find(
      (f) => f.key === "waits",
    );
    const { sent, user } = setup({ "Waits on": waits?.cell ?? {} });
    await user.click(button("Waits on"));
    await user.click(await screen.findByRole("option", { name: /Harbor/ }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0].body.changes).toEqual({
      waiting_on_party_id: partyId("Harbor Mutual"),
      asked_on: "2026-12-17",
    });
  });

  it("focus stays on the button as a pick turns a link into plain words, and back", async () => {
    const { user, show } = setup({ Who: doerCell(IDS.firm) });
    for (const [option, id] of [
      ["No one", null],
      [/Oak Fence/, partyId("Oak Fence Co")],
    ] as const) {
      const own = button("Who");
      await user.click(own);
      await user.click(await screen.findByRole("option", { name: option }));
      show({ Who: doerCell(id) });
      expect(button("Who")).toBe(own);
      expect(own).toHaveFocus();
    }
  });

  it("a cleared date says so, with what the cell clears beside it", async () => {
    const { sent, user } = setup({
      "Firm due": firmDueCell({
        ...BARE,
        firm_due: "2027-01-05",
        firm_due_set_by_party_id: IDS.firm,
      }),
    });
    await user.click(button("Firm due"));
    await user.click(screen.getByRole("button", { name: "Clear" }));
    await user.keyboard("They waived it{Enter}");
    await waitFor(() =>
      expect(toast()).toHaveTextContent(`${TASK.title}: Firm due cleared`),
    );
    expect(sent[0].body.changes).toEqual({
      firm_due: null,
      firm_due_set_by_party_id: null,
    });
  });

  it("a first firm due asks who set it, and sends one write", async () => {
    const { sent, user } = setup({ "Firm due": firmDueCell(BARE) });
    await user.click(button("Firm due"));
    await user.type(part("Firm due"), "2027-01-05{Enter}");
    expect(
      within(screen.getByRole("group", { name: "Set by" })).getByRole(
        "combobox",
      ),
    ).toHaveFocus();
    expect(sent).toEqual([]);
    await user.click(await screen.findByRole("option", { name: /Harbor/ }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0].body.changes).toEqual({
      firm_due: "2027-01-05",
      firm_due_set_by_party_id: partyId("Harbor Mutual"),
    });
  });

  it("a field being saved keeps its old words, busy, and opens nothing", async () => {
    let release: () => void = () => {};
    const hold = new Promise<void>((done) => (release = done));
    const { user } = setup(
      { Status: statusCell("task", "open", ["Ready", "primary"]) },
      { hold },
    );
    await user.click(button("Status"));
    await user.click(screen.getByRole("menuitemradio", { name: "On hold" }));
    expect(button("Status")).toHaveAttribute("aria-busy", "true");
    expect(screen.getByText("Ready")).toBeVisible();
    await user.click(button("Status"));
    expect(screen.queryByRole("menu")).toBeNull();
    await act(async () => release());
    await waitFor(() =>
      expect(button("Status")).not.toHaveAttribute("aria-busy"),
    );
  });
});

const LEAD: CellOut = {
  text: "14",
  value: 14,
  picker: textPicker("lead_time_days", true),
};
const lead = () => part(`Change Lead time: ${TASK.title}`);
const title = () => part(`Rename: ${TASK.title}`);

describe("TextEditor", () => {
  it("an unchanged text sends nothing", async () => {
    const { sent, user } = setup({ "Lead time": LEAD });
    await user.click(lead());
    await user.keyboard("{Enter}");
    await user.type(lead(), "1{Backspace}");
    await user.tab();
    expect(sent).toEqual([]);
  });

  it("a text stored with a space at its end is no change", async () => {
    const { sent, user } = setup({
      "Lead time": { ...LEAD, text: "14 ", value: "14 " },
    });
    await user.click(lead());
    expect(lead()).toHaveValue("14 ");
    await user.tab();
    expect(sent).toEqual([]);
  });

  it("Enter then leaving sends one write", async () => {
    let release: () => void = () => {};
    const hold = new Promise<void>((done) => (release = done));
    const { sent, user } = setup({ "Lead time": LEAD }, { hold });
    await user.type(lead(), "5{Enter}");
    await user.tab();
    await waitFor(() => expect(sent).toHaveLength(1));
    // The second is not taken for a refusal.
    expect(lead()).not.toBeInvalid();
    await act(async () => release());
    await waitFor(() =>
      expect(toast()).toHaveTextContent(`${TASK.title}: Lead time saved`),
    );
    expect(sent.map((s) => s.body)).toEqual([
      {
        changes: { lead_time_days: "145" },
        expect: { lead_time_days: "14" },
        why: "Changed on the Home page",
      },
    ]);
  });

  it("a blank title comes back, and a blank field is cleared", async () => {
    const { sent, user } = setup({ "Lead time": LEAD });
    await user.clear(title());
    await user.keyboard("{Enter}");
    expect(title()).toHaveValue(TASK.title);
    expect(sent).toEqual([]);
    await user.clear(lead());
    await user.tab();
    await waitFor(() =>
      expect(toast()).toHaveTextContent(`${TASK.title}: Lead time cleared`),
    );
    expect(sent[0].body.changes).toEqual({ lead_time_days: null });
  });

  it("a refused text stays, and is sent again only by Enter, till Escape", async () => {
    const { sent, user } = setup(
      { "Lead time": LEAD },
      { refuse: "Not a number of days" },
    );
    await user.clear(lead());
    await user.type(lead(), "soon");
    await user.tab();
    await waitFor(() =>
      expect(toast()).toHaveTextContent(`${TASK.title}: Not a number of days`),
    );
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
    expect(lead()).toHaveValue("soon");
    expect(lead()).toBeInvalid();
    await user.click(lead());
    await user.tab();
    expect(sent).toHaveLength(1);
    await user.click(lead());
    await user.keyboard("{Enter}");
    await waitFor(() => expect(sent).toHaveLength(2));
    await waitFor(() => expect(lead()).toBeInvalid());
    await user.keyboard("{Escape}");
    expect(lead()).toHaveValue("14");
    expect(lead()).not.toBeInvalid();
  });

  it("a pick right after a Tab saves both, and Undo does nothing while a write is on its way", async () => {
    let release: () => void = () => {};
    const hold = new Promise<void>((done) => (release = done));
    const { sent, user } = setup(
      {
        "Lead time": LEAD,
        Status: statusCell("task", "open", ["Ready", "primary"]),
      },
      { hold },
    );
    await user.type(lead(), "5");
    await user.tab();
    await user.click(button("Status"));
    await user.click(screen.getByRole("menuitemradio", { name: "On hold" }));
    await waitFor(() => expect(sent).toHaveLength(2));
    expect(sent.map((s) => s.body.changes)).toEqual([
      { lead_time_days: "145" },
      { status: "on_hold" },
    ]);
    await user.keyboard("{Control>}z{/Control}");
    expect(sent).toHaveLength(2);
    await act(async () => release());
    await waitFor(() =>
      expect(toast()).toHaveTextContent(`${TASK.title}: On hold`),
    );
    await user.keyboard("{Control>}z{/Control}");
    await waitFor(() => expect(sent.at(-1)?.path).toBe("/changes/c2/undo"));
  });

  it("a text that goes away with its record is saved, and one cancelled is not", async () => {
    const { sent, user, show } = setup({ "Lead time": LEAD });
    await user.type(lead(), "5{Escape}");
    show({});
    show({ "Lead time": LEAD });
    await user.type(lead(), "6");
    show({});
    await waitFor(() =>
      expect(toast()).toHaveTextContent(`${TASK.title}: Lead time saved`),
    );
    expect(sent.map((s) => s.body.changes)).toEqual([
      { lead_time_days: "146" },
    ]);
  });

  it("with nothing typed the Undo key runs the toast's Undo, and leaves a typed text to the browser", async () => {
    const { sent, user } = setup({ "Lead time": LEAD });
    await user.type(lead(), "5{Enter}");
    await waitFor(() =>
      expect(toast()).toHaveTextContent(`${TASK.title}: Lead time saved`),
    );
    await user.keyboard("6");
    await user.keyboard("{Control>}z{/Control}");
    expect(sent).toHaveLength(1);
    await user.keyboard("{Escape}");
    await user.keyboard("{Control>}z{/Control}");
    await waitFor(() => expect(sent.at(-1)?.path).toBe("/changes/c1/undo"));
  });

  it("a text undone while its field has focus comes back there", async () => {
    const { sent, user, show } = setup({
      "Lead time": { ...LEAD, text: "145", value: 145 },
    });
    await user.click(lead());
    show({ "Lead time": LEAD });
    expect(lead()).toHaveValue("14");
    expect(lead()).toHaveFocus();
    await user.keyboard("6{Enter}");
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0].body).toMatchObject({
      changes: { lead_time_days: "146" },
      expect: { lead_time_days: "14" },
    });
  });

  it("another person's change leaves the text being typed alone", async () => {
    const { user, show } = setup({ "Lead time": LEAD });
    await user.type(lead(), "5");
    const field = lead();
    show({ "Lead time": { ...LEAD, text: "30", value: 30 } });
    expect(lead()).toBe(field);
    expect(field).toHaveValue("145");
    await user.keyboard("{Escape}");
    expect(field).toHaveValue("30");
  });
});
