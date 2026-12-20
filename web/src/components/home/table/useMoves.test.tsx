import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ListKind, ReorderRequest, RowOut } from "@/api/generated/model";
import { PhoneList } from "@/components/home/phone/PhoneList";
import { useHomeList } from "@/hooks/useHomeList";
import { invalidateEntity } from "@/lib/query-keys";
import {
  type House,
  listRead,
  moveInHouse,
  newHouse,
  placementsRead,
} from "@/test/home/builders";
import { ListProviders } from "@/test/home/ListProviders";
import { pickersRead } from "@/test/home/record-builders";
import { server } from "@/test/server";
import { createTestQueryClient } from "@/test/test-utils";
import { rowTitle } from "./cells";
import { HomeTable } from "./HomeTable";

function List({
  kind,
  project,
  phone,
}: {
  kind: ListKind;
  project?: string;
  phone: boolean;
}) {
  const list = useHomeList(kind, project ? { project } : undefined);
  const shared = {
    read: list.read,
    kind,
    onAction: () => {},
    onAdd: () => {},
    emptyIcon: null,
  };
  if (phone) return <PhoneList {...shared} />;
  return (
    <HomeTable
      {...shared}
      hrefOf={(link) => `/home/${link.kind}/${link.id}`}
      onOpen={() => {}}
    />
  );
}

interface Sent {
  title: string;
  body: ReorderRequest;
}

/**
 * The projects' table or `phone` list, or the page of `project`'s steps, over a house
 * that moves as it is asked; `narrowed`, a read without its empty groups, as under a
 * filter, and `only` keeps just the rows titled so; `nest`, the titles of rows that have
 * two steps of their own. `refuse` answers the next move, `wait` holds the answers, `same` answers that
 * nothing changed, and `pickers` fails the choices' read.
 */
async function setup({
  sort,
  project,
  phone = false,
  narrowed = false,
  only,
  nest = [],
}: {
  sort?: string;
  project?: string;
  phone?: boolean;
  narrowed?: boolean;
  only?: string[];
  nest?: string[];
} = {}) {
  let house = newHouse();
  const back = new Map<string, House>();
  const sent: Sent[] = [];
  const refuse: {
    message?: string;
    wait?: Promise<void>;
    same?: boolean;
    pickers?: boolean;
  } = {};
  const titled = new Map(
    [...listRead("projects").rows, ...listRead("tasks").rows].map((r) => [
      r.id,
      rowTitle(r),
    ]),
  );
  server.use(
    http.get("/api/v1/home/pickers", () =>
      refuse.pickers
        ? HttpResponse.json(
            { error: { code: "CONFLICT", message: "Down" } },
            { status: 409 },
          )
        : HttpResponse.json({ ...pickersRead(), placements: placementsRead() }),
    ),
    http.get("/api/v1/home/:kind", ({ params, request }) => {
      const project = new URL(request.url).searchParams.get("project");
      const read = listRead(params.kind === "tasks" ? "tasks" : "projects", {
        ...house,
        sort: params.kind === "projects" ? sort : undefined,
        scope: { project: project ?? undefined },
      });
      const rows = read.rows
        .filter((r) => !only || only.includes(rowTitle(r)))
        .flatMap((r): RowOut[] => [
          r,
          ...(nest.includes(rowTitle(r)) ? ["one", "two"] : []).map(
            (n): RowOut => ({
              ...r,
              id: `${r.id}-${n}`,
              parent_id: r.id,
              depth: 2,
              reorder_group: null,
              can_drag: false,
              cells: { ...r.cells, title: { text: `${rowTitle(r)} ${n}` } },
            }),
          ),
        ]);
      const used = new Set(rows.map((r) => r.group_key));
      const groups = read.groups.filter(
        (g) =>
          !narrowed ||
          used.has(g.key) ||
          read.groups.some((c) => c.parent_key === g.key && used.has(c.key)),
      );
      return HttpResponse.json({ ...read, rows, groups });
    }),
    http.post("/api/v1/home/items/:id/reorder", async ({ params, request }) => {
      const id = String(params.id);
      const body = (await request.json()) as ReorderRequest;
      sent.push({ title: titled.get(id) ?? id, body });
      await refuse.wait;
      if (refuse.same) return HttpResponse.json({ change_id: null });
      if (refuse.message) {
        return HttpResponse.json(
          { error: { code: "INVALID", message: refuse.message } },
          { status: 422 },
        );
      }
      const change_id = `change-${sent.length}`;
      back.set(change_id, house);
      house = moveInHouse(house, id, body);
      return HttpResponse.json({ change_id });
    }),
    http.post("/api/v1/home/changes/:id/undo", ({ params }) => {
      house = back.get(String(params.id)) ?? house;
      return HttpResponse.json({ undone: true });
    }),
  );
  const client = createTestQueryClient();
  const { unmount } = render(
    <ListProviders url="/home/projects" client={client}>
      <List
        kind={project ? "tasks" : "projects"}
        project={project}
        phone={phone}
      />
    </ListProviders>,
  );
  await screen.findAllByRole("link");
  return {
    unmount,
    sent,
    refuse,
    user: userEvent.setup(),
    /** Someone else's move, and the refetch it brings. */
    elsewhere: async (title: string, body: ReorderRequest) => {
      house = moveInHouse(house, idOf(title), body);
      await act(() => invalidateEntity(client, "home"));
    },
  };
}

const idOf = (title: string) =>
  [...listRead("projects").rows, ...listRead("tasks").rows].find(
    (r) => rowTitle(r) === title,
  )?.id ?? "";
const groupOf = (title: string) => {
  const { reorder_group } =
    listRead("projects").rows.find((r) => rowTitle(r) === title) ?? {};
  if (!reorder_group) throw new Error(`no group of ${title}`);
  return reorder_group;
};
/** The titles of the rows shown, in order. */
const shown = () =>
  [...document.querySelectorAll("[data-row-title]")].map((t) => t.textContent);
const at = (title: string) => shown().indexOf(title);
const link = (title: string) => screen.getByRole("link", { name: title });
const grip = (title: string) =>
  screen.getByRole("button", { name: `Move ${title}` });
const press = (key: string, modifier: "altKey" | "ctrlKey") =>
  fireEvent.keyDown(document.activeElement ?? document.body, {
    key,
    [modifier]: true,
  });
const altUp = () => press("ArrowUp", "altKey");
const altDown = () => press("ArrowDown", "altKey");
const undoKey = () => press("z", "ctrlKey");
const rowOf = (title: string) => link(title).closest("tr") as HTMLElement;
/** A promise, and what resolves it. */
function gate() {
  let open = () => {};
  const wait = new Promise<void>((done) => {
    open = done;
  });
  return { wait, open };
}
const status = (words: string | RegExp) => screen.findByText(words);

beforeEach(() => {
  localStorage.clear();
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(1128);
});

describe("moving a row", () => {
  it("three Alt+Up presses send one request, keep focus, and are one Undo", async () => {
    const { sent, user } = await setup();
    const before = shown();
    link("Utilities and accounts").focus();
    altUp();
    expect(shown().slice(4, 6)).toEqual(["Utilities and accounts", "Kitchen"]);
    altUp();
    altUp();
    // Past Kitchen, into Must, past Move in.
    expect(at("Utilities and accounts")).toBe(at("Roof") + 1);
    expect(link("Utilities and accounts")).toHaveFocus();
    expect(sent).toEqual([]);
    expect(
      await status(/^Utilities and accounts: Move-in · Must/),
    ).toBeVisible();
    expect(sent).toEqual([
      {
        title: "Utilities and accounts",
        body: { group: groupOf("Move in"), before_id: idOf("Move in") },
      },
    ]);
    expect(link("Utilities and accounts")).toHaveFocus();
    expect(screen.queryByRole("button", { name: "Sort again" })).toBeNull();

    await user.click(screen.getByRole("button", { name: "Undo" }));
    expect(await status("Utilities and accounts: undone")).toBeVisible();
    expect(shown()).toEqual(before);
    expect(screen.queryByRole("button", { name: "Sort again" })).toBeNull();
  });

  it("is sent well before the run ends when focus leaves the row", async () => {
    const { sent } = await setup();
    link("Move in").focus();
    altUp();
    expect(sent).toEqual([]);
    act(() => link("Kitchen").focus());
    await waitFor(() => expect(sent).toHaveLength(1), { timeout: 250 });
    expect(await status(/^Move in: moved/)).toBeVisible();
  });

  it("is sent when the page goes away before the run ends", async () => {
    const { sent, unmount } = await setup();
    link("Move in").focus();
    altUp();
    unmount();
    await waitFor(() => expect(sent).toHaveLength(1), { timeout: 250 });
  });

  it("two quick moves go one at a time, each with the group it shows in", async () => {
    const { sent, refuse } = await setup();
    const { wait, open } = gate();
    refuse.wait = wait;
    link("Kitchen").focus();
    altUp();
    link("Utilities and accounts").focus();
    altUp();
    altUp();
    expect(shown().slice(2, 6)).toEqual([
      "Roof",
      "Move in",
      "Utilities and accounts",
      "Kitchen",
    ]);
    act(() => link("Roof").focus());
    await waitFor(() => expect(sent).toHaveLength(1));
    // The second waits for the first's answer.
    await act(() => new Promise((done) => setTimeout(done, 50)));
    expect(sent).toHaveLength(1);
    open();
    await waitFor(() => expect(sent).toHaveLength(2));
    expect(sent[1]).toEqual({
      title: "Utilities and accounts",
      body: { group: groupOf("Roof"), before_id: idOf("Kitchen") },
    });
    await status(/^Utilities and accounts: Move-in · Must/);
  });

  it("on the phone's list, which sends nothing as focus leaves a row, a run is sent as another row is moved", async () => {
    const { sent } = await setup({ phone: true });
    for (const title of ["Move in", "Utilities and accounts"]) {
      screen.getByRole("link", { name: new RegExp(`^${title}`) }).focus();
      altUp();
    }
    await waitFor(
      () =>
        expect(sent.map((s) => s.title)).toEqual([
          "Move in",
          "Utilities and accounts",
        ]),
      { timeout: 2000 },
    );
  });

  it("beside a row shown in a group it has left, sends the group shown", async () => {
    const { elsewhere, sent, user } = await setup();
    const should = groupOf("Kitchen");
    await elsewhere("Kitchen", { group: groupOf("Closing paperwork") });
    await screen.findByRole("button", { name: "Sort again" });
    link("Paint the bedrooms").focus();
    altUp();
    altUp();
    altUp();
    expect(at("Paint the bedrooms")).toBe(at("Kitchen") - 1);
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0].body).toEqual({ group: should, before_id: idOf("Kitchen") });
    await user.click(screen.getByRole("button", { name: "Sort again" }));
  });

  it("a move that changed nothing shows no toast", async () => {
    const { sent, refuse, user } = await setup();
    refuse.same = true;
    await user.click(grip("Move in"));
    await user.click(screen.getByRole("menuitem", { name: /^Move up/ }));
    await waitFor(() => expect(sent).toHaveLength(1));
    await waitFor(() => expect(at("Move in")).toBe(at("Roof") + 1));
    expect(screen.queryByText(/^Move in: /)).toBeNull();
  });

  it("focus follows the row as the Undo key takes it back to its group", async () => {
    await setup();
    link("Kitchen").focus();
    altUp();
    await status(/^Kitchen: Move-in · Must/);
    undoKey();
    await status("Kitchen: undone");
    expect(at("Kitchen")).toBe(at("Move in") + 1);
    expect(link("Kitchen")).toHaveFocus();
  });

  it("a refused move takes the server's order", async () => {
    const { refuse, user } = await setup();
    const before = shown();
    refuse.message = "Roof is not in that group; reload the list";
    await user.click(grip("Move in"));
    await user.click(screen.getByRole("menuitem", { name: /^Move up/ }));
    expect(at("Move in")).toBeLessThan(at("Roof"));
    expect(await status(`Move in: ${refuse.message}`)).toBeVisible();
    expect(shown()).toEqual(before);
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
  });

  it("a refusal takes the server's order while another person's move is held too", async () => {
    const { elsewhere, refuse, user } = await setup();
    await elsewhere("Roof", { group: groupOf("Kitchen") });
    await screen.findByRole("button", { name: "Sort again" });
    refuse.message = "Move in is not in that group; reload the list";
    await user.click(grip("Kitchen"));
    await user.click(screen.getByRole("menuitem", { name: /^Move down/ }));
    await status(`Kitchen: ${refuse.message}`);
    await waitFor(() =>
      expect(screen.queryByRole("button", { name: "Sort again" })).toBeNull(),
    );
    expect(shown().slice(2, 6)).toEqual([
      "Move in",
      "Kitchen",
      "Utilities and accounts",
      "Roof",
    ]);
  });

  it("from the grip, Alt+Down moves the row and opens no menu, as often as it is pressed", async () => {
    const { sent } = await setup();
    grip("Insurance fixes").focus();
    altDown();
    altDown();
    expect(shown().slice(0, 4)).toEqual([
      "Closing paperwork",
      "Insurance fixes",
      "Roof",
      "Move in",
    ]);
    expect(at("Insurance fixes")).toBe(1);
    expect(screen.queryByRole("menu")).toBeNull();
    expect(grip("Insurance fixes")).toHaveFocus();
    await waitFor(() => expect(sent).toHaveLength(1));
  });

  it("holds another person's move that lands while one is sent, behind Sort again", async () => {
    const { elsewhere, refuse, sent, user } = await setup();
    const { wait, open } = gate();
    refuse.wait = wait;
    link("Kitchen").focus();
    altDown();
    await waitFor(() => expect(sent).toHaveLength(1));
    await elsewhere("Roof", { group: groupOf("Solar") });
    open();
    await status(/^Kitchen: moved/);
    const again = await screen.findByRole("button", { name: "Sort again" });
    expect(at("Roof")).toBe(at("Move in") - 1);
    expect(at("Kitchen")).toBe(at("Utilities and accounts") + 1);
    await user.click(again);
    expect(shown().at(-1)).toBe("Roof");
  });

  it("to a group a narrowed list does not have shows there once it comes, with no Sort again", async () => {
    const { refuse, user } = await setup({ narrowed: true });
    const { wait, open } = gate();
    refuse.wait = wait;
    const before = shown();
    await user.click(grip("Roof"));
    await user.click(screen.getByRole("menuitem", { name: "Move to…" }));
    await user.type(await screen.findByRole("combobox"), "later must");
    await user.click(screen.getByRole("option", { name: "Later · Must" }));
    expect(shown()).toEqual(before);
    expect(rowOf("Roof")).toHaveClass("opacity-40");
    open();
    await status(/^Roof: Later · Must/);
    await waitFor(() => expect(shown().at(-1)).toBe("Roof"));
    expect(rowOf("Roof")).not.toHaveClass("opacity-40");
    expect(screen.queryByRole("button", { name: "Sort again" })).toBeNull();
  });

  it("to a group a narrowed list does not have, in the middle, ends in the server's order", async () => {
    const { user } = await setup({
      narrowed: true,
      only: ["Roof", "Move in", "Kitchen", "Solar"],
    });
    await user.click(grip("Roof"));
    await user.click(screen.getByRole("menuitem", { name: "Move to…" }));
    await user.type(await screen.findByRole("combobox"), "close must");
    await user.click(screen.getByRole("option", { name: "Close · Must" }));
    await status(/^Roof: Close · Must/);
    await waitFor(() => expect(shown()[0]).toBe("Roof"));
    expect(screen.queryByRole("button", { name: "Sort again" })).toBeNull();
  });

  it("leaves another person's move behind Sort again", async () => {
    const { elsewhere, user } = await setup();
    await elsewhere("Roof", { group: groupOf("Kitchen") });
    const again = await screen.findByRole("button", { name: "Sort again" });
    expect(at("Roof")).toBeLessThan(at("Move in"));
    await user.click(grip("Utilities and accounts"));
    await user.click(screen.getByRole("menuitem", { name: /^Move up/ }));
    await status(/^Utilities and accounts: moved/);
    expect(at("Roof")).toBeLessThan(at("Move in"));
    await user.click(again);
    expect(at("Roof")).toBe(at("Kitchen") + 1);
  });

  it("the menu says where each move lands, and Move to… lists every other group", async () => {
    const { sent, user } = await setup();
    await user.click(grip("Roof"));
    const items = screen.getAllByRole("menuitem");
    expect(items.map((i) => i.textContent)).toEqual([
      "Move upAlt+↑Close · Must",
      "Move downAlt+↓After Move in",
      "Move to…",
    ]);
    await user.click(items[2]);
    const dialog = await screen.findByRole("dialog", { name: "Move Roof to" });
    const box = await within(dialog).findByRole("combobox");
    expect(screen.queryByRole("menu")).toBeNull();
    expect(box).toHaveFocus();
    await user.type(box, "must");
    const options = within(dialog).getAllByRole("option");
    expect(options.map((o) => o.textContent)).not.toContain("Move-in · Must");
    await user.click(
      within(dialog).getByRole("option", { name: "Later · Must" }),
    );
    expect(await status(/^Roof: Later · Must/)).toBeVisible();
    expect(sent[0].body).not.toHaveProperty("before_id");
    expect(shown().at(-1)).toBe("Roof");
    expect(grip("Roof")).toHaveFocus();
  });

  it("the grip's menu keeps focus on its own button, with editors after it in the row", async () => {
    const { user } = await setup();
    await user.click(grip("Roof"));
    await user.click(screen.getByRole("menuitem", { name: /^Move down/ }));
    expect(await status("Roof: moved")).toBeVisible();
    expect(grip("Roof")).toHaveFocus();
  });

  it("Alt+Down from a cell's editor moves the row, opens nothing, and keeps focus on the cell", async () => {
    await setup();
    const cell = () =>
      screen.getByRole("button", { name: "Change Status: Roof" });
    cell().focus();
    altDown();
    expect(shown().slice(at("Move in"), at("Move in") + 2)).toEqual([
      "Move in",
      "Roof",
    ]);
    expect(screen.queryByRole("menu")).toBeNull();
    expect(await status("Roof: moved")).toBeVisible();
    expect(cell()).toHaveFocus();
  });

  it("a key move closes the toast of the move before, so the Undo key takes back no older one", async () => {
    const { sent, user } = await setup();
    await user.click(grip("Roof"));
    await user.click(screen.getByRole("menuitem", { name: /^Move down/ }));
    expect(await status("Roof: moved")).toBeVisible();
    link("Kitchen").focus();
    altDown();
    expect(screen.queryByText("Roof: moved")).toBeNull();
    undoKey();
    expect(await screen.findByRole("button", { name: "Undo" })).toBeVisible();
    expect(sent.map((s) => s.title)).toEqual(["Roof", "Kitchen"]);
    expect(screen.queryByText("Roof: undone")).toBeNull();
  });

  it("a step moved to another expanded project shows there, and Undo brings it back", async () => {
    const { user } = await setup();
    for (const title of ["Roof", "Kitchen"]) {
      await user.click(screen.getByRole("button", { name: `Steps: ${title}` }));
    }
    const step = "Tear off and replace";
    await screen.findByRole("rowheader", { name: step });
    await screen.findByRole("rowheader", { name: "Order cabinet handles" });
    const before = shown();
    await user.click(grip(step));
    await user.click(screen.getByRole("menuitem", { name: "Move to…" }));
    const box = await screen.findByRole("combobox");
    await user.type(box, "kit");
    await user.click(screen.getByRole("option", { name: "Kitchen" }));
    expect(await status(/^Tear off and replace: Kitchen/)).toBeVisible();
    expect(at(step)).toBe(at("Utilities and accounts") - 1);
    expect(grip(step)).toHaveFocus();
    expect(screen.queryByRole("button", { name: "Sort again" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Undo" }));
    await status(`${step}: undone`);
    expect(shown()).toEqual(before);
  });

  it("a step on its way to a project that does not show it fades in its place, the second of two as well", async () => {
    const { sent, refuse, user } = await setup({ project: idOf("Roof") });
    const { wait, open } = gate();
    refuse.wait = wait;
    const before = shown();
    const steps = [
      "Tear off and replace",
      "Photograph the attic before work starts",
    ];
    for (const step of steps) {
      await user.click(grip(step));
      await user.click(screen.getByRole("menuitem", { name: "Move to…" }));
      await user.type(await screen.findByRole("combobox"), "kit");
      await user.click(screen.getByRole("option", { name: "Kitchen" }));
    }
    expect(shown()).toEqual(before);
    for (const step of steps) expect(rowOf(step)).toHaveClass("opacity-40");
    expect(rowOf("Book a start date")).not.toHaveClass("opacity-40");
    expect(sent).toHaveLength(1);
    open();
    await status(/^Photograph the attic before work starts: Kitchen/);
    expect(shown()).toEqual(before.filter((t) => !steps.includes(t ?? "")));
  });

  it("a step with steps of its own, moved to another project, comes back above them on Undo", async () => {
    const step = "Tear off and replace";
    const { user } = await setup({ project: idOf("Roof"), nest: [step] });
    const before = shown();
    expect(at(`${step} one`)).toBe(at(step) + 1);
    await user.click(grip(step));
    await user.click(screen.getByRole("menuitem", { name: "Move to…" }));
    await user.type(await screen.findByRole("combobox"), "kit");
    await user.click(screen.getByRole("option", { name: "Kitchen" }));
    await status(`${step}: Kitchen`);
    await user.click(screen.getByRole("button", { name: "Undo" }));
    await status(`${step}: undone`);
    await waitFor(() => expect(shown()).toEqual(before));
    expect(screen.queryByRole("button", { name: "Sort again" })).toBeNull();
  });

  it("Move to… keeps its choices when a later read of them fails", async () => {
    const { elsewhere, refuse, user } = await setup();
    await user.click(grip("Roof"));
    await user.click(screen.getByRole("menuitem", { name: "Move to…" }));
    const before = (await screen.findAllByRole("option")).length;
    refuse.pickers = true;
    await elsewhere("Solar", { group: groupOf("Solar") });
    await act(() => new Promise((done) => setTimeout(done, 20)));
    expect(screen.getAllByRole("option")).toHaveLength(before);
    expect(screen.getByRole("combobox")).toHaveFocus();
  });

  it("Move to… a folded group unfolds it", async () => {
    const { user } = await setup();
    const fold = () => screen.getByRole("button", { name: /^Year 1, / });
    await user.click(fold());
    await user.click(grip("Roof"));
    await user.click(screen.getByRole("menuitem", { name: "Move to…" }));
    await user.type(await screen.findByRole("combobox"), "year sho");
    await user.click(screen.getByRole("option", { name: "Year 1 · Should" }));
    expect(fold()).toHaveAttribute("aria-expanded", "true");
    expect(grip("Roof")).toHaveFocus();
    await status(/^Roof: Year 1 · Should/);
  });

  it("a step's keys stop at its project's edge", async () => {
    const { sent, user } = await setup();
    await user.click(screen.getByRole("button", { name: "Steps: Roof" }));
    const first = "Book a start date";
    await screen.findByRole("rowheader", { name: first });
    link(first).focus();
    altUp();
    expect(await status(`${first}: first in Roof`)).toBeInTheDocument();
    expect(sent).toEqual([]);
  });
});

describe("a table that does not drag now", () => {
  it("a sorted table greys the grips and opens no menu", async () => {
    const { sent, user } = await setup({ sort: "due" });
    expect(grip("Roof")).toHaveAttribute("aria-disabled", "true");
    expect(grip("Roof")).toHaveAttribute("tabindex", "-1");
    await user.click(grip("Roof"));
    expect(screen.queryByRole("menu")).toBeNull();
    link("Roof").focus();
    altUp();
    await screen.findByText("Sorted by Due", { selector: "[role=status]" });
    // Its projects' steps do not drag either, and say so alike.
    await user.click(screen.getByRole("button", { name: "Steps: Roof" }));
    await screen.findByRole("rowheader", { name: "Book a start date" });
    expect(grip("Book a start date")).toHaveAttribute("aria-disabled", "true");
    expect(sent).toEqual([]);
  });
});
