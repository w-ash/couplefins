import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ListChecks } from "lucide-react";
import { type ComponentProps, StrictMode, useEffect } from "react";
import { useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ListResponse, RowOut } from "@/api/generated/model";
import { AnnounceProvider, useAnnounce } from "@/hooks/useAnnounce";
import { emptyRead, listRead, withRow } from "@/test/home/builders";
import { ListProviders } from "@/test/home/ListProviders";
import { rowTitle } from "./cells";
import { HomeTable } from "./HomeTable";
import { TableToolbar } from "./TableToolbar";

const KIND = "tasks";

function Search() {
  return <output data-testid="search">{useLocation().search}</output>;
}

type Props = Partial<ComponentProps<typeof HomeTable>>;

function Page({ read, ...props }: Props) {
  return (
    <>
      <h1 id="page-title">Tasks</h1>
      <TableToolbar read={read} kind={KIND} page="tasks" />
      <HomeTable
        read={read}
        kind={KIND}
        hrefOf={(link) => `/home/${link.kind}/${link.id}`}
        onOpen={() => {}}
        onAction={() => {}}
        emptyIcon={<ListChecks />}
        labelledBy="page-title"
        {...props}
      />
      <Search />
    </>
  );
}

function setup(props: Props = {}, url = "/home/tasks") {
  const view = render(
    <ListProviders url={url}>
      <Page {...props} />
    </ListProviders>,
  );
  return {
    ...view,
    user: userEvent.setup(),
    search: () => screen.getByTestId("search").textContent ?? "",
    rerenderWith: (next: Props) =>
      view.rerender(
        <ListProviders url={url}>
          <Page {...next} />
        </ListProviders>,
      ),
  };
}

let width = 1128;
beforeEach(() => {
  localStorage.clear();
  width = 1128;
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockImplementation(
    () => width,
  );
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

const house = listRead("tasks");
const keyOf = (label: string) =>
  house.groups.find((g) => g.label === label)?.key ?? "";
/** The house's row titled `title`. */
const houseRow = (title: string) =>
  house.rows.find((r) => rowTitle(r) === title) as RowOut;
const headers = () =>
  screen.getAllByRole("columnheader").map((h) => h.textContent);
const rowOf = (title: string) =>
  screen.getByRole("rowheader", { name: title }).closest("tr") as HTMLElement;
const foldButton = (label: string) =>
  screen.getByRole("button", { name: new RegExp(`^${label}, \\d+$`) });
const stored = (key: string) =>
  JSON.parse(localStorage.getItem(`couplefins:home:${key}`) ?? "null");
const cols = (container: HTMLElement) =>
  [...container.querySelectorAll("col")].map((c) => c.style.width);

describe("HomeTable columns", () => {
  it("shows Tasks by project with the grouped Project and Phase hidden", () => {
    setup({ read: house });
    expect(headers()).toEqual([
      "Done",
      "Task",
      "Status",
      "Who",
      "Due",
      "Waits on",
      "Place",
    ]);
  });

  it("drops columns by rank to keep the title's least width", () => {
    width = 812;
    setup({ read: house });
    expect(headers()).toEqual(["Done", "Task", "Status", "Who", "Due"]);
  });

  it("shows hidden columns that fit past the title's cap on a wide pane", () => {
    width = 1608;
    const { container } = setup({ read: house });
    expect(headers()).toEqual([
      "Done",
      "Task",
      "Status",
      "Who",
      "Due",
      "Waits on",
      "Place",
      "Firm due",
      "Changed",
    ]);
    expect(cols(container)[1]).toBe("612px");
    expect(screen.getByRole("table")).toHaveStyle({ width: "1608px" });
  });

  it("sorts through the URL param from a header, and clears it on a second click", async () => {
    const { user, search } = setup({ read: house });
    await user.click(screen.getByRole("button", { name: "Due" }));
    expect(search()).toBe("?sort=due");

    const again = setup(
      { read: listRead("tasks", { sort: "due" }) },
      "/home/tasks?sort=due",
    );
    const due = again.container.querySelector('th[aria-sort="ascending"]');
    expect(due?.textContent).toBe("Due");
    await user.click(
      within(again.container).getByRole("button", { name: "Due" }),
    );
    expect(within(again.container).getByTestId("search").textContent).toBe("");
  });

  it("resizes a column by its handle's keys, and restores it on double-click", async () => {
    // Wide enough that a 480 px Waits on still fits beside the title.
    width = 1608;
    const { user } = setup({ read: house });
    const handle = screen.getByRole("separator", { name: "Resize Waits on" });
    expect(handle).toHaveAttribute("aria-valuenow", "240");
    handle.focus();
    await user.keyboard("{ArrowRight}");
    expect(handle).toHaveAttribute("aria-valuenow", "248");
    expect(handle).toHaveAttribute("aria-valuetext", "248 pixels");
    await user.keyboard("{Shift>}{ArrowLeft}{/Shift}");
    expect(handle).toHaveAttribute("aria-valuenow", "216");
    await user.keyboard("{Home}");
    expect(handle).toHaveAttribute("aria-valuenow", "160");
    await user.keyboard("{End}");
    expect(handle).toHaveAttribute("aria-valuenow", "480");
    expect(stored("table:tasks")).toEqual({
      hidden: {},
      widths: { waits: 480 },
    });
    await user.dblClick(handle);
    expect(handle).toHaveAttribute("aria-valuenow", "240");
  });

  it("resizes by a pointer drag: the column widens and the title narrows by as much", () => {
    const { container } = setup({ read: house });
    // Lead, Task, Status, Who, Due, Waits on, Place.
    expect(cols(container)).toEqual([
      "36px",
      "328px",
      "104px",
      "176px",
      "128px",
      "240px",
      "116px",
    ]);
    const handle = screen.getByRole("separator", { name: "Resize Waits on" });
    fireEvent.pointerDown(handle, { button: 0, clientX: 500, pointerId: 1 });
    fireEvent.pointerMove(handle, { clientX: 540, pointerId: 1 });
    expect(cols(container)[5]).toBe("280px");
    fireEvent.pointerUp(handle, { pointerId: 1 });
    expect(cols(container)[1]).toBe("288px");
    expect(cols(container)[5]).toBe("280px");
  });

  it("puts a drag's width back on Escape", () => {
    const { container } = setup({ read: house });
    const handle = screen.getByRole("separator", { name: "Resize Waits on" });
    fireEvent.pointerDown(handle, { button: 0, clientX: 500, pointerId: 1 });
    fireEvent.pointerMove(handle, { clientX: 560, pointerId: 1 });
    fireEvent.keyDown(document, { key: "Escape" });
    fireEvent.pointerUp(handle, { pointerId: 1 });
    expect(cols(container)[5]).toBe("240px");
    expect(stored("table:tasks")).toBeNull();
  });

  it("never drops a column by widening it: the drag stops where the title reaches its least", () => {
    // 1128: the title has 328, so Place (rank 2, the first to drop) may take 88 more.
    const { container } = setup({ read: house });
    const handle = screen.getByRole("separator", { name: "Resize Place" });
    fireEvent.pointerDown(handle, { button: 0, clientX: 500, pointerId: 1 });
    fireEvent.pointerMove(handle, { clientX: 600, pointerId: 1 });
    expect(headers()).toContain("Place");
    expect(cols(container)[1]).toBe("240px");
    expect(cols(container)[6]).toBe("204px");
    fireEvent.pointerUp(handle, { pointerId: 1 });
    expect(stored("table:tasks")).toEqual({
      hidden: {},
      widths: { place: 204 },
    });
    expect(headers()).toContain("Place");
  });
});

describe("a change of what the table shows", () => {
  it("goes to the top on a list page, and keeps the place under a record's body", () => {
    const was = Element.prototype.scrollTo;
    const scrollTo = vi.fn();
    Element.prototype.scrollTo = scrollTo;
    try {
      const sorted = { ...house, sort: "due" };
      const list = setup({ read: house });
      list.rerenderWith({ read: sorted });
      expect(scrollTo).toHaveBeenCalledWith({ top: 0 });
      list.unmount();

      scrollTo.mockClear();
      const record = setup({ read: house, before: <p>The record</p> });
      record.rerenderWith({ read: sorted, before: <p>The record</p> });
      expect(scrollTo).not.toHaveBeenCalled();
    } finally {
      Element.prototype.scrollTo = was;
    }
  });
});

describe("the Columns menu", () => {
  it("shows its dot only once the person hid a column", async () => {
    const { user } = setup({ read: house });
    // Project and Phase are hidden by the grouping: no dot.
    await user.click(screen.getByRole("button", { name: "Columns" }));
    await user.click(screen.getByRole("checkbox", { name: /^Waits on/ }));
    expect(
      screen.getByRole("button", { name: "Columns, some hidden" }),
    ).toBeInTheDocument();
  });

  it("hides a column, shows a grouped one, and resets both", async () => {
    const { user } = setup({ read: house });
    await user.click(screen.getByRole("button", { name: "Columns" }));
    const menu = screen.getByRole("dialog", { name: "Columns" });
    expect(
      within(menu).getByRole("checkbox", { name: /^Task/ }),
    ).toBeDisabled();
    const project = within(menu).getByRole("checkbox", { name: /^Project/ });
    expect(project).not.toBeChecked();
    expect(project.closest("label")).toHaveTextContent("Grouped");

    await user.click(within(menu).getByRole("checkbox", { name: /^Waits on/ }));
    await user.click(project);
    expect(headers()).toContain("Project");
    expect(headers()).not.toContain("Waits on");
    expect(stored("table:tasks")).toEqual({
      hidden: { waits: true, project: false },
      widths: {},
    });

    await user.click(within(menu).getByRole("button", { name: "Reset" }));
    expect(headers()).toContain("Waits on");
    expect(headers()).not.toContain("Project");
    expect(within(menu).getByRole("button", { name: "Reset" })).toBeDisabled();
  });

  it("marks a column dropped for width as having no room, with no dot", async () => {
    width = 812;
    const { user } = setup({ read: house });
    await user.click(screen.getByRole("button", { name: "Columns" }));
    const place = screen.getByRole("checkbox", { name: /^Place/ });
    expect(place).toBeChecked();
    expect(place.closest("label")).toHaveTextContent("No room");
  });

  it("switches every row to Comfortable and keeps the choice, dropping no column", async () => {
    const { user } = setup({ read: house });
    await user.click(screen.getByRole("button", { name: "Columns" }));
    await user.click(screen.getByRole("radio", { name: "Comfortable" }));
    expect(rowOf("Book a start date").firstElementChild).toHaveClass("h-11");
    expect(localStorage.getItem("couplefins:home:density")).toBe("comfortable");
    expect(headers()).toHaveLength(7);
  });
});

describe("groups", () => {
  it("fold with their count, and the fold is kept only while it differs from the server's", async () => {
    const { user, unmount } = setup({ read: house });
    const roof = foldButton("Roof");
    expect(roof).toHaveAttribute("aria-expanded", "true");
    expect(screen.getAllByRole("textbox", { name: "Add task" }).length).toBe(6);
    await user.click(roof);
    expect(foldButton("Roof")).toHaveAttribute("aria-expanded", "false");
    expect(
      screen.queryByRole("rowheader", { name: "Book a start date" }),
    ).toBeNull();
    expect(screen.getAllByRole("textbox", { name: "Add task" }).length).toBe(5);
    expect(stored("folds:tasks")).toEqual({
      [`project:${keyOf("Roof")}`]: true,
    });

    unmount();
    const again = setup({ read: house });
    expect(foldButton("Roof")).toHaveAttribute("aria-expanded", "false");
    await again.user.click(foldButton("Roof"));
    expect(stored("folds:tasks")).toEqual({});
  });

  it("start folded where the server says, and fold or unfold all from the Group menu", async () => {
    const dated = setup({ read: listRead("tasks", { view: "by_date" }) });
    expect(foldButton("Later")).toHaveAttribute("aria-expanded", "false");
    expect(foldButton("Late")).toHaveAttribute("aria-expanded", "true");
    expect(stored("folds:tasks")).toBeNull();
    dated.unmount();

    const { user, container } = setup({ read: house });
    await user.click(screen.getByRole("button", { name: "Group" }));
    await user.click(screen.getByRole("menuitem", { name: "Fold all" }));
    const table = within(within(container).getByRole("table"));
    const folds = (expanded: boolean) =>
      table.queryAllByRole("button", { expanded, name: /, \d+$/ });
    expect(folds(false)).toHaveLength(6);
    await user.click(screen.getByRole("button", { name: "Group" }));
    await user.click(screen.getByRole("menuitem", { name: "Unfold all" }));
    expect(folds(false)).toHaveLength(0);
    expect(stored("folds:tasks")).toEqual({});
  });

  it("show no Add row under a group that continues on a page not loaded", () => {
    setup({ read: listRead("tasks", { size: 150, pages: 1 }) });
    // The first page holds ten whole groups; the tenth is complete only once page two shows another.
    expect(screen.getAllByRole("textbox", { name: "Add task" })).toHaveLength(
      9,
    );
  });
});

describe("an Add row", () => {
  it("is described by its group, and keeps its name", () => {
    setup({ read: house });
    const adding = house.groups.filter((g) => g.adds.length > 0);
    expect(
      screen
        .getAllByRole("textbox", { name: "Add task" })
        .map((field) => field.getAttribute("aria-description")),
    ).toEqual(adding.map((g) => g.label));
  });
});

describe("rows", () => {
  it("hold a Tab stop per control in a task row: the grip, the circle, the title and each editor", () => {
    setup({ read: house });
    const row = rowOf("Book a start date");
    const stops = [
      ...row.querySelectorAll<HTMLElement>("a, button, [tabindex]"),
    ];
    expect(
      stops.map((s) => s.getAttribute("aria-label") ?? s.textContent),
    ).toEqual([
      "Move Book a start date",
      "Mark done: Book a start date",
      "Book a start date",
      "Change Status: Book a start date",
      "Change Who: Book a start date",
      "Change Due: Book a start date",
    ]);
  });

  it("open the record from anywhere but a control, and a row with no link opens nothing", async () => {
    const onOpen = vi.fn();
    const onAction = vi.fn();
    const noLink = withRow(house, houseRow("Tear off and replace").id, (r) => ({
      ...r,
      link: null,
    }));
    const { user } = setup({ read: noLink, onOpen, onAction });

    const row = rowOf("Book a start date");
    await user.click(within(row).getByText("Roof", { selector: "span" }));
    expect(onOpen).toHaveBeenCalledWith(houseRow("Book a start date").link);
    await user.click(within(row).getByRole("button", { name: /^Mark done:/ }));
    expect(onAction).toHaveBeenCalledTimes(1);
    expect(onOpen).toHaveBeenCalledTimes(1);

    const plain = rowOf("Tear off and replace");
    expect(within(plain).queryByRole("link")).toBeNull();
    await user.click(plain);
    expect(onOpen).toHaveBeenCalledTimes(1);
  });

  it("mark the open row", () => {
    setup({ read: house, openId: house.rows[3].id });
    const rows = screen
      .getAllByRole("row")
      .filter((r) => r.getAttribute("aria-current"));
    expect(rows).toHaveLength(1);
    expect(rows[0].firstElementChild).toHaveClass(
      "shadow-[inset_2px_0_0_var(--primary)]",
    );
  });

  it("draw a decision as a diamond with no button of its own", () => {
    setup({ read: listRead("decisions") });
    const row = rowOf("Countertop");
    expect(
      within(row.firstElementChild as HTMLElement).getByRole("button"),
    ).toHaveAccessibleName("Move Countertop");
    expect(row.firstElementChild).toHaveTextContent("Decision");
    expect(row.querySelector(".rotate-45")).toHaveClass("border-warning");
  });

  it("run the row's toggle as sent: its presence, its write and its label", async () => {
    const onAction = vi.fn();
    const done = house.rows.find((r) => r.done);
    // Done, but the read sends no toggle: no button.
    const read = withRow(house, done?.id ?? "", (r) => ({
      ...r,
      toggle: null,
    }));
    const { user, unmount } = setup({ read });
    expect(
      within(rowOf("Get three roof quotes")).queryByRole("button", {
        name: /^(Reopen|Mark done)/,
      }),
    ).toBeNull();
    unmount();

    // The read's words name the circle, and a press runs the read's action.
    const relabeled = withRow(house, done?.id ?? "", (r) => ({
      ...r,
      toggle: r.toggle && { ...r.toggle, label: "Open again" },
    }));
    setup({ read: relabeled, onAction });
    const circle = screen.getByRole("button", {
      name: "Open again: Get three roof quotes",
    });
    expect(circle).not.toHaveAttribute("aria-pressed");
    await user.click(circle);
    const row = relabeled.rows.find((r) => r.id === done?.id);
    expect(onAction).toHaveBeenCalledWith(row, row?.toggle);

    const proposal = rowOf("Insulate the attic while the roof is open");
    expect(
      within(proposal).queryByRole("button", { name: /^Mark done/ }),
    ).toBeNull();
    expect(
      proposal.querySelector("[aria-hidden] .border-dashed"),
    ).not.toBeNull();
  });

  it("carry the full words as a title where they may be cut", () => {
    const long =
      "Ask the city whether the back-steps handrail needs its own permit or can ride on the roof permit";
    setup({ read: house });
    expect(screen.getByRole("link", { name: long })).toHaveAttribute(
      "title",
      long,
    );
    const waits = within(rowOf(long)).getAllByRole("cell")[4];
    expect(waits).toHaveTextContent("City building office · asked Dec 10");
    expect(
      within(waits).getByTitle("City building office · asked Dec 10"),
    ).toBeInTheDocument();
  });

  it("render nothing for a missing value, and no doer as an empty avatar and the server's words", () => {
    setup({ read: house });
    const row = rowOf("Regrade the soil by the back corner");
    const cells = within(row).getAllByRole("cell");
    // Lead, Status, Who, Due, Waits on, Place.
    expect(cells[3]).toHaveTextContent(/^$/);
    expect(cells[4]).toHaveTextContent(/^$/);
    expect(cells[2]).toHaveTextContent("Nobody yet");
    expect(cells[2].querySelector(".border-dashed")).not.toBeNull();
  });
});

describe("the held order", () => {
  it("keeps a changed row in place, then Sort again takes the server's order", async () => {
    const { user, rerenderWith } = setup({ read: house });
    const roof = keyOf("Roof");
    const first = houseRow("Book a start date");
    const rest = house.rows.filter((r) => r !== first);
    const moved: ListResponse = {
      ...house,
      rows: [
        ...rest.filter((r) => r.group_key === roof),
        {
          ...first,
          cells: { ...first.cells, status: { text: "Ready", tone: "primary" } },
        },
        ...rest.filter((r) => r.group_key !== roof),
      ],
    };
    rerenderWith({ read: moved });
    const roofTitles = house.rows
      .filter((r) => r.group_key === roof)
      .map(rowTitle);
    const titles = () =>
      [...document.querySelectorAll("th[scope=row]")]
        .map((r) => r.textContent)
        .filter((title) => roofTitles.includes(title ?? ""))
        .slice(0, 2);
    expect(titles()).toEqual(["Book a start date", "Tear off and replace"]);
    expect(
      within(rowOf("Book a start date")).getByText("Ready"),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Sort again" }));
    expect(titles()).toEqual(["Tear off and replace", "Get three roof quotes"]);
    expect(screen.queryByRole("button", { name: "Sort again" })).toBeNull();
  });

  it("keeps a group in place when the server moves it, then Sort again takes the server's order", async () => {
    const { user, rerenderWith, container } = setup({ read: house });
    const groupNames = () =>
      within(within(container).getByRole("table"))
        .getAllByRole("button", { expanded: true })
        .map((b) => b.textContent);
    const shown = groupNames();
    const [first, ...rest] = house.groups;
    rerenderWith({ read: { ...house, groups: [...rest, first] } });
    expect(groupNames()).toEqual(shown);

    await user.click(screen.getByRole("button", { name: "Sort again" }));
    expect(groupNames()).toEqual([...shown.slice(1), shown[0]]);
  });

  it("drops a row that leaves the read", () => {
    const { rerenderWith } = setup({ read: house });
    rerenderWith({
      read: {
        ...house,
        rows: house.rows.filter((r) => r !== houseRow("Book a start date")),
      },
    });
    expect(
      screen.queryByRole("rowheader", { name: "Book a start date" }),
    ).toBeNull();
  });
});

describe("states", () => {
  it("say one line when empty, with what the list adds", () => {
    setup({ read: emptyRead(house, "No open tasks") });
    expect(
      screen.getByRole("heading", { name: "No open tasks" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add task" })).toBeVisible();
    expect(headers()).toContain("Task");
  });

  it("offer Clear search for an empty search, and Clear filters for empty filters", async () => {
    const searched = setup(
      { read: emptyRead(listRead("tasks", { q: "skylight" }), "No matches") },
      "/home/tasks?q=skylight",
    );
    await searched.user.click(
      within(screen.getByRole("table")).getByRole("button", {
        name: "Clear search",
      }),
    );
    expect(searched.search()).toBe("");
    searched.unmount();

    const filtered = setup(
      {
        read: emptyRead(
          listRead("tasks", { filters: { status: ["on_hold"] } }),
          "No matches",
        ),
      },
      "/home/tasks?filter=status%3Aon_hold",
    );
    await filtered.user.click(
      screen.getByRole("button", { name: "Clear filters" }),
    );
    expect(filtered.search()).toBe("");
  });

  it("show a spinner named Loading before the first read, and no loading state on a refetch", () => {
    const { rerenderWith, container } = setup({ read: undefined });
    expect(screen.getByText("Loading").closest("[role=status]")).not.toBeNull();
    expect(screen.getByText("Loading")).toHaveClass("sr-only");
    expect(container.querySelector(".animate-pulse")).toBeNull();
    // Group holds its place, off, until the read lands.
    expect(screen.getByRole("button", { name: "Group" })).toBeDisabled();

    rerenderWith({ read: house });
    rerenderWith({
      read: withRow(house, house.rows[0].id, (r) => ({ ...r, done: true })),
    });
    expect(screen.queryByText("Loading")).toBeNull();
    expect(container.querySelector("[aria-busy]")).toBeNull();

    rerenderWith({ read: house, changing: true });
    expect(screen.getByRole("table")).toHaveAttribute("aria-busy", "true");
    expect(
      screen.getByRole("rowheader", { name: "Book a start date" }),
    ).toBeInTheDocument();
  });

  it("keep the rows under a failed refetch, and fail a first load with Try again", () => {
    const failed = setup({ read: undefined, error: new Error("down") });
    expect(screen.getByRole("alert")).toHaveTextContent("Could not load");
    expect(
      screen.getByRole("button", { name: "Try again" }),
    ).toBeInTheDocument();
    failed.unmount();

    setup({ read: house, error: new Error("down") });
    expect(screen.getByText("Could not refresh")).toBeInTheDocument();
    expect(
      screen.getByRole("rowheader", { name: "Book a start date" }),
    ).toBeInTheDocument();
  });

  it("load the next page from Load more and focus its first new title", async () => {
    const full = listRead("tasks", { size: 150 });
    const first = listRead("tasks", { size: 150, pages: 1 });
    const onLoadMore = vi.fn();
    const { user, rerenderWith } = setup({ read: first, onLoadMore });
    await user.click(screen.getByRole("button", { name: "Load more" }));
    expect(onLoadMore).toHaveBeenCalledTimes(1);
    rerenderWith({ read: full, onLoadMore });
    expect(document.activeElement).toBe(screen.getAllByRole("link")[100]);
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
  });

  it("forget a failed Load more: a later new row takes no focus and is not announced", async () => {
    const first = listRead("tasks", { size: 150, pages: 1 });
    const { user, rerenderWith } = setup({ read: first, onLoadMore: vi.fn() });
    await user.click(screen.getByRole("button", { name: "Load more" }));
    rerenderWith({ read: first, loadingMore: true });
    rerenderWith({ read: first, loadMoreError: new Error("down") });
    const focused = document.activeElement;
    vi.useFakeTimers();
    // A refetch brings a row the person added.
    const added = { ...first.rows[0], id: "task-added" };
    rerenderWith({ read: { ...first, rows: [...first.rows, added] } });
    act(() => vi.advanceTimersByTime(1000));
    expect(document.activeElement).toBe(focused);
    expect(screen.queryByText("More rows loaded")).toBeNull();
  });

  it("load the next page once per scroll to the foot, and leave it to Load more while the foot stays in view", () => {
    const watched: ((entries: { isIntersecting: boolean }[]) => void)[] = [];
    vi.stubGlobal(
      "IntersectionObserver",
      class {
        constructor(
          callback: (entries: { isIntersecting: boolean }[]) => void,
        ) {
          watched.push(callback);
        }
        observe() {}
        disconnect() {}
      },
    );
    const onLoadMore = vi.fn();
    const first = listRead("tasks", { size: 250, pages: 1 });
    const { rerenderWith } = setup({ read: first, onLoadMore });
    const near = (yes: boolean) =>
      act(() => watched.at(-1)?.([{ isIntersecting: yes }]));
    near(true);
    expect(onLoadMore).toHaveBeenCalledTimes(1);

    // The page lands and the foot is still in view: no second load on its own.
    rerenderWith({ read: first, onLoadMore, loadingMore: true });
    rerenderWith({
      read: listRead("tasks", { size: 250, pages: 2 }),
      onLoadMore,
    });
    near(true);
    expect(onLoadMore).toHaveBeenCalledTimes(1);
    expect(
      screen.getByRole("button", { name: "Load more" }),
    ).toBeInTheDocument();

    // Scrolled away and back: it loads again.
    near(false);
    near(true);
    expect(onLoadMore).toHaveBeenCalledTimes(2);
    vi.unstubAllGlobals();
  });

  it("show a failed next page in place with Try again", async () => {
    const onLoadMore = vi.fn();
    const { user } = setup({
      read: listRead("tasks", { size: 150, pages: 1 }),
      loadMoreError: new Error("down"),
      onLoadMore,
    });
    await user.click(
      within(screen.getByRole("alert")).getByRole("button", {
        name: "Try again",
      }),
    );
    expect(onLoadMore).toHaveBeenCalled();
  });
});

describe("the toolbar", () => {
  it("writes each filter value as a repeated param, opening on its first option, with a chip that clears it", async () => {
    const { user, search } = setup({ read: house });
    await user.click(screen.getByRole("button", { name: "Filter" }));
    const dialog = screen.getByRole("dialog", { name: "Filter" });
    expect(within(dialog).queryByRole("tablist")).toBeNull();
    const late = within(dialog).getByRole("checkbox", { name: /^Late/ });
    await user.click(late);
    await user.click(
      within(dialog).getByRole("checkbox", { name: /^Waiting/ }),
    );
    expect(new URLSearchParams(search()).getAll("filter")).toEqual([
      "status:late",
      "status:waiting",
    ]);
    await user.keyboard("{Escape}");
    expect(screen.getByRole("button", { name: "Filter" })).toHaveFocus();
    await user.click(screen.getByRole("button", { name: "Filter" }));
    expect(
      within(screen.getByRole("dialog", { name: "Filter" })).getAllByRole(
        "checkbox",
      )[0],
    ).toHaveFocus();
    await user.keyboard("{Escape}");
    await user.click(
      screen.getByRole("button", { name: "Remove Status: Late, Waiting" }),
    );
    expect(search()).toBe("");
    expect(screen.getByRole("button", { name: "Filter" })).toHaveFocus();
  });

  it("sets the search after typing rests, and Escape clears it", () => {
    vi.useFakeTimers();
    const { search } = setup({ read: house });
    const box = screen.getByRole("textbox", { name: "Search tasks" });
    fireEvent.change(box, { target: { value: "roof" } });
    act(() => vi.advanceTimersByTime(200));
    expect(search()).toBe("");
    act(() => vi.advanceTimersByTime(60));
    expect(search()).toBe("?q=roof");
    fireEvent.keyDown(box, { key: "Escape" });
    expect(search()).toBe("");
    expect(box).toHaveValue("");
  });

  it("clears search on Escape only while focus is in search", async () => {
    const { user } = setup({ read: house });
    const box = screen.getByRole("textbox", { name: "Search tasks" });
    await user.type(box, "roof");
    await user.click(screen.getByRole("button", { name: "Filter" }));
    await user.keyboard("{Escape}");
    const filter = screen.getByRole("button", { name: "Filter" });
    expect(filter).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(box).toHaveValue("roof");
    box.focus();
    await user.keyboard("{Escape}");
    expect(box).toHaveValue("");
  });

  it("hides Group where the read has one grouping", () => {
    setup({ read: listRead("tasks", { view: "by_date" }) });
    expect(screen.queryByRole("button", { name: /^Group/ })).toBeNull();
  });

  it("names Group alone, and its menu checks the grouping in use", async () => {
    const { user } = setup({ read: house });
    await user.click(screen.getByRole("button", { name: "Group" }));
    expect(
      screen.getByRole("menuitemradio", { name: "Project", checked: true }),
    ).toBeInTheDocument();
  });

  it("goes back to order from the sorted line, focusing Group", async () => {
    const { user, search } = setup(
      { read: listRead("tasks", { sort: "due" }) },
      "/home/tasks?sort=due&group=status",
    );
    expect(screen.getAllByText(/Sorted by Due/).length).toBeGreaterThan(0);
    await user.click(screen.getByRole("button", { name: "Back to order" }));
    expect(search()).toBe("");
    expect(screen.getByRole("button", { name: /^Group/ })).toHaveFocus();
  });
});

/** Speaks once as it mounts. */
function SaysOnMount() {
  const announce = useAnnounce();
  useEffect(() => announce("More rows loaded"), [announce]);
  return null;
}

/** Speaks its words through `useAnnounce`, all in one tick. */
function Speaker({ words = ["Sorted"] }: { words?: string[] }) {
  const announce = useAnnounce();
  return (
    <button
      type="button"
      onClick={() => {
        for (const w of words) announce(w);
      }}
    >
      Say
    </button>
  );
}

describe("useAnnounce", () => {
  it("speaks two announcements made in one tick, both, in turn", () => {
    vi.useFakeTimers();
    render(
      <AnnounceProvider>
        <Speaker words={["Order changed", "More rows loaded"]} />
      </AnnounceProvider>,
    );
    const region = screen.getByRole("status");
    const heard: string[] = [];
    const listen = () => {
      const text = region.textContent ?? "";
      if (text && heard.at(-1) !== text) heard.push(text);
    };
    fireEvent.click(screen.getByRole("button", { name: "Say" }));
    for (let i = 0; i < 6; i++) {
      act(() => vi.advanceTimersByTime(100));
      listen();
    }
    expect(heard).toEqual(["Order changed", "More rows loaded"]);
  });

  it("speaks the same words again", () => {
    vi.useFakeTimers();
    render(
      <AnnounceProvider>
        <Speaker />
      </AnnounceProvider>,
    );
    const region = screen.getByRole("status");
    fireEvent.click(screen.getByRole("button", { name: "Say" }));
    act(() => vi.advanceTimersByTime(400));
    expect(region).toHaveTextContent("Sorted");
    fireEvent.click(screen.getByRole("button", { name: "Say" }));
    expect(region).toHaveTextContent(/^$/);
    act(() => vi.advanceTimersByTime(100));
    expect(region).toHaveTextContent("Sorted");
  });

  it("still speaks after StrictMode remounts it with an announcement pending", () => {
    vi.useFakeTimers();
    render(
      <StrictMode>
        <AnnounceProvider>
          <SaysOnMount />
        </AnnounceProvider>
      </StrictMode>,
    );
    act(() => vi.advanceTimersByTime(400));
    expect(screen.getByRole("status")).toHaveTextContent("More rows loaded");
  });

  it("warns in development when no provider is mounted", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    render(<Speaker />);
    fireEvent.click(screen.getByRole("button", { name: "Say" }));
    expect(warn).toHaveBeenCalledWith(expect.stringContaining("Sorted"));
  });
});
