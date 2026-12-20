import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { AddOut } from "@/api/generated/model";
import { useIdentityStore } from "@/lib/identity";
import { useTypedAdds } from "@/lib/typed-adds";
import { addItem, addPlace, IDS } from "@/test/home/items";
import { ListProviders } from "@/test/home/ListProviders";
import { pickersRead } from "@/test/home/record-builders";
import { server } from "@/test/server";
import { AddDialog } from "./AddDialog";
import { AddField, addKey } from "./AddField";

/** The Adds in one row, over a server that keeps what it is sent. */
function setup(
  adds: AddOut[],
  {
    hold,
    refuse,
    only,
  }: {
    hold?: Promise<void>;
    refuse?: string;
    /** The one name the server refuses; none refuses each. */
    only?: string;
  } = {},
) {
  const sent: { path: string; body: unknown }[] = [];
  server.use(
    http.get("/api/v1/home/pickers", () => HttpResponse.json(pickersRead())),
    http.post("/api/v1/home/*", async ({ request }) => {
      const path = new URL(request.url).pathname.replace("/api/v1/home", "");
      const body = (await request.json().catch(() => null)) as {
        title?: string;
      } | null;
      sent.push({ path, body });
      await hold;
      if (refuse && (!only || body?.title === only)) {
        return HttpResponse.json(
          { error: { code: "VALIDATION_ERROR", message: refuse } },
          { status: 422 },
        );
      }
      if (path.endsWith("/undo")) return HttpResponse.json({ undone: true });
      const change_id = path === "/items" ? "c1" : null;
      return HttpResponse.json({ id: "new", change_id }, { status: 201 });
    }),
  );
  const view = (shown: AddOut[]) => (
    <ListProviders url="/home/tasks">
      <button type="button">Elsewhere</button>
      {shown.map((add) => (
        <AddField key={addKey(add)} add={add} className="" />
      ))}
    </ListProviders>
  );
  const { rerender } = render(view(adds));
  return {
    sent,
    user: userEvent.setup(),
    show: (shown: AddOut[]) => rerender(view(shown)),
  };
}

// What is typed for an Add outlives its page.
beforeEach(() => {
  useTypedAdds.setState({}, true);
  useIdentityStore.getState().clearIdentity();
});
const task = () => addItem("task", { parent_id: IDS.project });
/** A promise, and what settles it. */
function held() {
  let release = () => {};
  const hold = new Promise<void>((done) => {
    release = done;
  });
  return { hold, release: () => release() };
}

const field = (name = "Add task") => screen.getByRole("textbox", { name });
const toast = () =>
  screen.getAllByRole("status").find((el) => el.tagName === "P") as Element;

describe("the Add row", () => {
  it("Enter adds with the group's values and keeps the field", async () => {
    const add = task();
    const { sent, user } = setup([add]);
    await user.type(field(), "  Order tiles {Enter}");
    await waitFor(() =>
      expect(toast()).toHaveTextContent("Order tiles: added"),
    );
    expect(sent).toEqual([
      {
        path: "/items",
        body: {
          type: "task",
          title: "Order tiles",
          parent_id: add.defaults?.parent_id,
          fields: {},
          why: "Added on the Home page",
        },
      },
    ]);
    await waitFor(() => expect(field()).toHaveValue(""));
    expect(field()).toHaveFocus();
    // Nothing typed, so the key is the toast's Undo.
    await user.keyboard("{Meta>}z{/Meta}");
    await waitFor(() => expect(sent.at(-1)?.path).toBe("/changes/c1/undo"));
  });

  it("leaving adds nothing and keeps the text", async () => {
    const { sent, user } = setup([task()]);
    await user.type(field(), "Order tiles");
    await user.click(screen.getByRole("button", { name: "Elsewhere" }));
    expect(field()).toHaveValue("Order tiles");
    await user.tab({ shift: true });
    expect(sent).toEqual([]);
  });

  it("Escape clears the Add row", async () => {
    const { sent, user } = setup([task()]);
    await user.type(field(), "Order tiles{Escape}");
    expect(field()).toHaveValue("");
    expect(field()).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(sent).toEqual([]);
  });

  it("a refused Add keeps its text", async () => {
    const { user } = setup([task()], { refuse: "A title is too long" });
    await user.type(field(), "Order tiles{Enter}");
    await waitFor(() =>
      expect(toast()).toHaveTextContent("Order tiles: A title is too long"),
    );
    await waitFor(() => expect(field()).toHaveAttribute("aria-invalid"));
    expect(field()).toHaveValue("Order tiles");
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
    await user.type(field(), " soon");
    expect(field()).not.toHaveAttribute("aria-invalid");
  });

  it("a double Enter adds one", async () => {
    const { hold, release } = held();
    const { sent, user } = setup([task()], { hold });
    await user.type(field(), "Order tiles{Enter}{Enter}");
    expect(field()).toHaveValue("");
    release();
    await waitFor(() =>
      expect(toast()).toHaveTextContent("Order tiles: added"),
    );
    expect(sent).toHaveLength(1);
  });

  it("takes the next name while one is sent, and sends them in order", async () => {
    const { hold, release } = held();
    const { sent, user } = setup([task()], { hold });
    await user.type(field(), "Order tiles{Enter}Buy tarps{Enter}Call Ann");
    expect(field()).toHaveValue("Call Ann");
    expect(field()).not.toHaveAttribute("readonly");
    await waitFor(() => expect(sent).toHaveLength(1));
    release();
    await waitFor(() => expect(toast()).toHaveTextContent("Buy tarps: added"));
    expect(sent.map((s) => (s.body as { title: string }).title)).toEqual([
      "Order tiles",
      "Buy tarps",
    ]);
    expect(field()).toHaveValue("Call Ann");
  });

  it("a refused name leaves the one being typed, and the toast names it", async () => {
    const { hold, release } = held();
    const { sent, user } = setup([task()], {
      hold,
      refuse: "That title is taken",
      only: "Order tiles",
    });
    await user.type(field(), "Order tiles{Enter}Buy");
    release();
    await waitFor(() =>
      expect(toast()).toHaveTextContent("Order tiles: That title is taken"),
    );
    expect(field()).toHaveValue("Buy");
    expect(field()).not.toHaveAttribute("aria-invalid");
    // The one after it is sent all the same.
    await user.type(field(), " tarps{Enter}");
    await waitFor(() => expect(toast()).toHaveTextContent("Buy tarps: added"));
    expect(sent).toHaveLength(2);
  });

  it("each refused name comes back in turn, as the field empties", async () => {
    const { hold, release } = held();
    const { sent, user } = setup([task()], { hold, refuse: "No connection" });
    await user.type(field(), "Tiles{Enter}Tarps{Enter}Ladder{Enter}");
    release();
    await waitFor(() =>
      expect(toast()).toHaveTextContent("Ladder: No connection"),
    );
    expect(field()).toHaveValue("Tiles");
    expect(field()).toHaveAttribute("aria-invalid", "true");
    await user.keyboard("{Escape}");
    expect(field()).toHaveValue("Tarps");
    expect(field()).toHaveAttribute("aria-invalid", "true");
    // Sent again and refused again, it waits behind the last one.
    await user.keyboard("{Enter}");
    expect(field()).toHaveValue("Ladder");
    await waitFor(() =>
      expect(toast()).toHaveTextContent("Tarps: No connection"),
    );
    expect(sent).toHaveLength(4);
    await user.keyboard("{Escape}");
    expect(field()).toHaveValue("Tarps");
    await user.keyboard("{Escape}");
    expect(field()).toHaveValue("");
  });

  it("a name refused before another is added waits for the half typed one to go", async () => {
    const { hold, release } = held();
    const { user } = setup([task()], {
      hold,
      refuse: "That title is taken",
      only: "Tarps",
    });
    await user.type(field(), "Tiles{Enter}Tarps{Enter}Ladder{Enter}Half");
    release();
    await waitFor(() => expect(toast()).toHaveTextContent("Ladder: added"));
    expect(field()).toHaveValue("Half");
    expect(field()).not.toHaveAttribute("aria-invalid");
    await user.keyboard(" typed{Enter}");
    expect(field()).toHaveValue("Tarps");
    expect(field()).toHaveAttribute("aria-invalid", "true");
    await waitFor(() => expect(toast()).toHaveTextContent("Half typed: added"));
    expect(field()).toHaveValue("Tarps");
  });

  it.each([
    ["no one", null],
    ["another person", IDS.bob],
  ])("sends and brings back nothing once %s is logged in", async (_, next) => {
    const { hold, release } = held();
    const { sent, user } = setup([task()], { hold, refuse: "Log in first" });
    const logIn = (currentPersonId: string | null) =>
      useIdentityStore.setState({ currentPersonId });
    logIn(IDS.alice);
    await user.type(field(), "Tiles{Enter}Tarps{Enter}Ladder{Enter}");
    await waitFor(() => expect(sent).toHaveLength(1));
    logIn(next);
    release();
    // One of the next person's own goes after all that waited.
    await user.type(field(), "Mine{Enter}");
    await waitFor(() =>
      expect(toast()).toHaveTextContent("Mine: Log in first"),
    );
    expect(sent.map((s) => (s.body as { title: string }).title)).toEqual([
      "Tiles",
      "Mine",
    ]);
    expect(Object.values(useTypedAdds.getState())).toEqual([["Mine"]]);
  });

  it("Enter that ends a composed word adds nothing", async () => {
    const { sent, user } = setup([task()]);
    await user.type(field(), "Order tiles");
    fireEvent.keyDown(field(), { key: "Enter", isComposing: true });
    expect(field()).toHaveValue("Order tiles");
    expect(sent).toEqual([]);
  });

  it("brings the row into view once the new one shows", async () => {
    const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
    render(
      <ListProviders url="/home/tasks">
        <ul>
          <li>
            <AddField add={task()} className="" />
          </li>
        </ul>
      </ListProviders>,
    );
    server.use(
      http.post("/api/v1/home/items", () =>
        HttpResponse.json({ id: "new", change_id: "c1" }, { status: 201 }),
      ),
    );
    const user = userEvent.setup();
    await user.type(field(), "Order tiles{Enter}");
    await waitFor(() => expect(scroll).toHaveBeenCalledTimes(1));
    expect(scroll.mock.contexts[0]).toBe(screen.getByRole("listitem"));
    expect(scroll).toHaveBeenCalledWith({ block: "nearest" });
    scroll.mockRestore();
  });

  it("keeps its own text beside the same Add elsewhere on the page", async () => {
    const add = task();
    render(
      <ListProviders url="/home/projects">
        <AddField add={add} className="" />
        <AddDialog at="panel">
          <AddField add={add} className="" />
        </AddDialog>
      </ListProviders>,
    );
    const [here, there] = screen.getAllByRole("textbox", { name: "Add task" });
    await userEvent.type(here, "Order tiles");
    expect(there).toHaveValue("");
  });

  it("an added party has no Undo", async () => {
    const { sent, user } = setup([
      {
        label: "Add firm",
        name_label: "Name",
        type: "party",
        defaults: { kind: "firm" },
      },
    ]);
    await user.type(field("Add firm"), "Oak Fence Co{Enter}");
    await waitFor(() =>
      expect(toast()).toHaveTextContent("Oak Fence Co: added"),
    );
    expect(sent).toEqual([
      {
        path: "/parties",
        body: {
          name: "Oak Fence Co",
          kind: "firm",
          fields: {},
          why: "Added on the Home page",
        },
      },
    ]);
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
  });

  it("a place goes in the place its row names", async () => {
    const { sent, user } = setup([addPlace(IDS.house)]);
    await user.type(field("Add place"), "Porch{Enter}");
    await waitFor(() => expect(toast()).toHaveTextContent("Porch: added"));
    expect(sent[0]).toEqual({
      path: "/places",
      body: {
        name: "Porch",
        fields: { part_of_id: IDS.house },
        why: "Added on the Home page",
      },
    });
  });

  it("text outlives a row that goes, and a row that goes while typed in says so", async () => {
    const add = task();
    const { user, show } = setup([add]);
    await user.type(field(), "Order tiles");
    await user.click(screen.getByRole("button", { name: "Elsewhere" }));
    show([]);
    expect(toast()).toBeEmptyDOMElement();
    show([add]);
    expect(field()).toHaveValue("Order tiles");
    await user.click(field());
    show([]);
    expect(toast()).toHaveTextContent("Order tiles: not added");
    show([add]);
    expect(field()).toHaveValue("Order tiles");
  });
});

describe("an Add that asks", () => {
  it("opens the dialog, and sends what it asked", async () => {
    const { sent, user, show } = setup([
      addItem("task", { doer_party_id: IDS.firm }, "Summit Roofing"),
    ]);
    await user.click(
      screen.getByRole("button", { name: "Add task for Summit Roofing" }),
    );
    const dialog = within(
      await screen.findByRole("dialog", {
        name: "Add task for Summit Roofing",
      }),
    );
    const save = dialog.getByRole("button", { name: "Add" });
    await user.type(
      dialog.getByRole("textbox", { name: "Title" }),
      "Call{Enter}",
    );
    expect(dialog.getByRole("combobox", { name: "Project" })).toHaveFocus();
    expect(sent).toEqual([]);
    // The group it was opened from goes with another person's change.
    show([]);
    expect(dialog.getByRole("textbox", { name: "Title" })).toHaveValue("Call");
    await waitFor(() =>
      expect(dialog.getByRole("option", { name: "Roof" })).toBeInTheDocument(),
    );
    await user.selectOptions(
      dialog.getByRole("combobox", { name: "Project" }),
      "Roof",
    );
    await user.click(save);
    await waitFor(() => expect(toast()).toHaveTextContent("Call: added"));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(sent[0].body).toEqual({
      type: "task",
      title: "Call",
      parent_id: IDS.project,
      fields: { doer_party_id: IDS.firm },
      why: "Added on the Home page",
    });
  });

  it("stays open with its text when it is refused", async () => {
    const { user } = setup([addItem("task")], { refuse: "Not today" });
    await user.click(screen.getByRole("button", { name: "Add task" }));
    const dialog = within(await screen.findByRole("dialog"));
    await user.type(dialog.getByRole("textbox", { name: "Title" }), "Call");
    await user.selectOptions(
      await dialog.findByRole("combobox", { name: "Project" }),
      await dialog.findByRole("option", { name: "Roof" }),
    );
    await user.click(dialog.getByRole("button", { name: "Add" }));
    expect(await dialog.findByRole("alert")).toHaveTextContent("Not today");
    expect(toast()).toBeEmptyDOMElement();
    expect(dialog.getByRole("textbox", { name: "Title" })).toHaveValue("Call");
  });

  it("closed while it is sent, it leaves the next dialog and says a refusal", async () => {
    const { hold, release } = held();
    const { sent, user } = setup([addItem("task")], {
      hold,
      refuse: "Not today",
    });
    const open = async () => {
      await user.click(screen.getByRole("button", { name: "Add task" }));
      return within(await screen.findByRole("dialog"));
    };
    const first = await open();
    await user.type(first.getByRole("textbox", { name: "Title" }), "Call");
    await user.selectOptions(
      first.getByRole("combobox", { name: "Project" }),
      await first.findByRole("option", { name: "Roof" }),
    );
    await user.click(first.getByRole("button", { name: "Add" }));
    await waitFor(() => expect(sent).toHaveLength(1));
    await user.click(first.getByRole("button", { name: "Cancel" }));
    const second = await open();
    await user.type(second.getByRole("textbox", { name: "Title" }), "Half");
    release();
    await waitFor(() => expect(toast()).toHaveTextContent("Call: Not today"));
    expect(second.getByRole("textbox", { name: "Title" })).toHaveValue("Half");
    expect(second.queryByRole("alert")).toBeNull();
  });
});
