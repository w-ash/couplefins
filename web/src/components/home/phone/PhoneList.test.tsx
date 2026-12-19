import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ListChecks } from "lucide-react";
import type { ComponentProps } from "react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";
import type { ListResponse } from "@/api/generated/model";
import { AnnounceProvider } from "@/hooks/useAnnounce";
import { emptyRead, listRead } from "@/test/home/builders";
import { PhoneList } from "./PhoneList";

type Props = Partial<ComponentProps<typeof PhoneList>>;

function setup(props: Props = {}) {
  const calls = {
    onAction: vi.fn(),
    onAdd: vi.fn(),
    onRetry: vi.fn(),
    onLoadMore: vi.fn(),
  };
  const view = (next: Props) => (
    <MemoryRouter initialEntries={["/home/tasks"]}>
      <AnnounceProvider>
        <PhoneList
          read={next.read}
          kind="tasks"
          emptyIcon={<ListChecks />}
          addType="task"
          {...calls}
          {...next}
        />
      </AnnounceProvider>
    </MemoryRouter>
  );
  const { rerender } = render(view(props));
  return {
    ...calls,
    user: userEvent.setup(),
    rerenderWith: (next: Props) => rerender(view(next)),
  };
}

const house = listRead("tasks");
const DOWN = new ApiError(409, "CONFLICT", "Down");
const rowOf = (title: string) =>
  screen
    .getAllByRole("listitem")
    .find((li) => li.textContent?.startsWith(title)) as HTMLElement;
const titles = () =>
  [...document.querySelectorAll("li[data-row-id] .line-clamp-2")]
    .map((t) => t.textContent)
    .slice(0, 2);

beforeEach(() => localStorage.clear());

describe("PhoneList", () => {
  it("lists each group's rows in a list named by the group, with no table and no status badge", () => {
    setup({ read: house });
    expect(screen.queryByRole("table")).toBeNull();
    const roof = screen.getByRole("list", { name: "Roof" });
    const row = within(roof).getAllByRole("listitem")[0];
    expect(row).toHaveTextContent("Book a start date");
    // The meta line carries the status, in the late tone.
    expect(within(row).getByText("Late · Summit Roofing · Dec 9")).toHaveClass(
      "text-destructive-muted-foreground",
    );
    expect(within(row).queryByText("Late")).toBeNull();
  });

  it("opens a record from one link around the row's title and meta", () => {
    setup({ read: house });
    const link = within(rowOf("Book a start date")).getByRole("link");
    expect(link).toHaveAttribute(
      "href",
      expect.stringMatching(/^\/home\/tasks\//),
    );
    expect(link).toHaveTextContent("Late · Summit Roofing · Dec 9");
  });

  it("marks a task done from its 44 px circle, through the row's toggle", async () => {
    const { onAction, user } = setup({ read: house });
    const circle = screen.getByRole("button", {
      name: "Mark done: Book a start date",
    });
    expect(circle).toHaveClass("size-11");
    await user.click(circle);
    expect(onAction).toHaveBeenCalledWith(
      expect.objectContaining({ id: house.rows[0].id }),
      expect.objectContaining({ key: "done" }),
    );
  });

  it("folds a group under the table's fold key, and an Add row adds to its group", async () => {
    const { onAdd, user } = setup({ read: house });
    const fold = screen.getByRole("button", { name: /^Roof, \d+/ });
    expect(fold).toHaveAttribute("aria-expanded", "true");
    await user.click(screen.getAllByRole("button", { name: "Add task" })[0]);
    expect(onAdd).toHaveBeenCalledWith(
      expect.objectContaining({ label: "Roof" }),
    );
    await user.click(fold);
    expect(fold).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("list", { name: "Roof" })).toBeNull();
    expect(localStorage.length).toBe(1);
  });

  it("shows a spinner until the first read", () => {
    setup();
    expect(screen.getByText("Loading")).toHaveClass("sr-only");
  });

  it("shows the first read's failure in the server's words, with Try again", async () => {
    const { onRetry, user } = setup({ error: DOWN });
    expect(screen.getByRole("alert")).toHaveTextContent("Down");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(onRetry).toHaveBeenCalled();
  });

  it("keeps the rows under a refetch's failure", () => {
    setup({ read: house, error: DOWN });
    expect(screen.getByText("Down")).toBeVisible();
    expect(screen.getByRole("list", { name: "Roof" })).toBeVisible();
  });

  it("shows an empty list's words with its Add", async () => {
    const { onAdd, user } = setup({ read: emptyRead(house, "No open tasks") });
    expect(
      screen.getByRole("heading", { name: "No open tasks" }),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Add task" }));
    expect(onAdd).toHaveBeenCalledWith(null);
  });

  it("keeps a changed row in place, then Sort again takes the server's order", async () => {
    const { user, rerenderWith } = setup({ read: house });
    const [first, second, ...rest] = house.rows;
    const moved: ListResponse = { ...house, rows: [second, first, ...rest] };
    rerenderWith({ read: moved });
    expect(titles()).toEqual(["Book a start date", "Tear off and replace"]);
    await user.click(screen.getByRole("button", { name: "Sort again" }));
    expect(titles()).toEqual(["Tear off and replace", "Book a start date"]);
    expect(screen.queryByRole("button", { name: "Sort again" })).toBeNull();
  });

  it("keeps a group in place when the server moves it, then Sort again takes the server's order", async () => {
    const { user, rerenderWith } = setup({ read: house });
    const groupNames = () =>
      screen
        .getAllByRole("button", { expanded: true })
        .map((b) => b.textContent);
    const shown = groupNames();
    const [first, ...rest] = house.groups;
    rerenderWith({ read: { ...house, groups: [...rest, first] } });
    expect(groupNames()).toEqual(shown);

    await user.click(screen.getByRole("button", { name: "Sort again" }));
    expect(groupNames()).toEqual([...shown.slice(1), shown[0]]);
  });

  it("ends in Load more while a next page waits, and in its failure with Try again", async () => {
    const read = { ...house, next_cursor: "100" };
    const { user, onLoadMore, rerenderWith } = setup({ read });
    await user.click(screen.getByRole("button", { name: "Load more" }));
    expect(onLoadMore).toHaveBeenCalledTimes(1);
    rerenderWith({ read, loadMoreError: DOWN });
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(onLoadMore).toHaveBeenCalledTimes(2);
  });

  it("shows Clear filters while the address holds a filter", () => {
    render(
      <MemoryRouter initialEntries={["/home/tasks?filter=who:alice"]}>
        <AnnounceProvider>
          <PhoneList
            read={house}
            kind="tasks"
            onAction={() => {}}
            emptyIcon={<ListChecks />}
          />
        </AnnounceProvider>
      </MemoryRouter>,
    );
    expect(screen.getByRole("button", { name: "Clear filters" })).toBeVisible();
  });

  it("shows Clear filters once on an empty filtered list", () => {
    const empty = emptyRead(house, "No tasks match");
    const filtered = {
      ...empty,
      controls: {
        ...empty.controls,
        filters: [{ key: "who", label: "Who", options: [], active: ["alice"] }],
      },
    };
    render(
      <MemoryRouter initialEntries={["/home/tasks?filter=who:alice"]}>
        <AnnounceProvider>
          <PhoneList
            read={filtered}
            kind="tasks"
            onAction={() => {}}
            emptyIcon={<ListChecks />}
          />
        </AnnounceProvider>
      </MemoryRouter>,
    );
    expect(
      screen.getAllByRole("button", { name: "Clear filters" }),
    ).toHaveLength(1);
  });
});
