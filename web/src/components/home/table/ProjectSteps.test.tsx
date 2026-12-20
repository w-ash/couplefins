import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { listRead } from "@/test/home/builders";
import { IDS } from "@/test/home/items";
import { ListProviders } from "@/test/home/ListProviders";
import { server } from "@/test/server";
import { HomeTable } from "./HomeTable";
import { TableToolbar } from "./TableToolbar";

const projects = listRead("projects");

/** The projects' table at `url`, and each read of a project's steps it asks for. */
function setup(url = "/home/projects", read = projects) {
  const asked: string[] = [];
  server.use(
    http.get("/api/v1/home/tasks", ({ request }) => {
      const { search, searchParams } = new URL(request.url);
      asked.push(search);
      const project = searchParams.get("project") ?? undefined;
      return HttpResponse.json(listRead("tasks", { scope: { project } }));
    }),
  );
  const view = render(
    <ListProviders url={url}>
      <TableToolbar read={read} kind="projects" page="projects" />
      <HomeTable
        read={read}
        kind="projects"
        hrefOf={(link) => `/home/${link.kind}/${link.id}`}
        onOpen={() => {}}
        onAction={() => {}}
        emptyIcon={null}
      />
    </ListProviders>,
  );
  return { ...view, asked, user: userEvent.setup() };
}

const chevron = (title: string) =>
  screen.getByRole("button", { name: `Steps: ${title}` });
const FIRST = "Book a start date";

beforeEach(() => {
  localStorage.clear();
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(1128);
});

describe("a project's steps", () => {
  it("an expanded project reads its steps once and stays expanded", async () => {
    // The page's own view and sort are not the steps'.
    const { asked, user, unmount } = setup("/home/projects?view=mine&sort=due");
    expect(chevron("Roof")).toHaveAttribute("aria-expanded", "false");
    await user.click(chevron("Roof"));
    await screen.findByRole("rowheader", { name: FIRST });
    expect(asked).toEqual([`?project=${IDS.project}`]);
    expect(chevron("Roof")).toHaveAttribute("aria-expanded", "true");
    unmount();

    setup();
    expect(chevron("Roof")).toHaveAttribute("aria-expanded", "true");
    await screen.findByRole("rowheader", { name: FIRST });
  });

  it("are its open ones after its row, then an Add row for a task and a decision in it", async () => {
    const { user } = setup();
    await user.click(chevron("Roof"));
    const step = await screen.findByRole("rowheader", { name: FIRST });
    const roof = screen.getByRole("rowheader", { name: "Roof" });
    expect(roof.closest("tr")?.nextElementSibling).toBe(step.closest("tr"));
    expect(
      screen.queryByRole("rowheader", { name: "Get three roof quotes" }),
    ).toBeNull();
    const add = screen.getByRole("textbox", { name: "Add task" });
    expect(add).toHaveAttribute("aria-description", "Roof");
    const row = add.closest("tr");
    expect(row).toHaveAttribute("data-under", IDS.project);
    // The second starts on the column after the title's.
    const cells = [...(row as HTMLTableRowElement).cells];
    const columns = (step.closest("tr") as HTMLTableRowElement).cells.length;
    expect(cells.map((c) => c.colSpan)).toEqual([1, 1, columns - 2]);
    expect(
      within(cells[2]).getByRole("textbox", { name: "Add decision" }),
    ).toBeVisible();
  });

  it("keep both Adds where the title is the one column that shows", async () => {
    const only = listRead("projects");
    const columns = only.columns.filter((c) =>
      ["check", "title"].includes(c.kind),
    );
    const { user } = setup("/home/projects", { ...only, columns });
    await user.click(chevron("Roof"));
    const task = await screen.findByRole("textbox", { name: "Add task" });
    expect(task.closest("td")).toContainElement(
      screen.getByRole("textbox", { name: "Add decision" }),
    );
  });

  it("show for every project with steps from the Group menu, and hide again", async () => {
    const { user } = setup();
    const choose = async (name: string) => {
      await user.click(screen.getByRole("button", { name: "Group" }));
      await user.click(screen.getByRole("menuitem", { name }));
    };
    await choose("Show all steps");
    const open = screen.getAllByRole("button", { name: /^Steps: / });
    expect(open).toHaveLength(
      projects.rows.filter((r) => r.has_children).length,
    );
    for (const button of open) {
      expect(button).toHaveAttribute("aria-expanded", "true");
    }
    await screen.findByRole("rowheader", { name: FIRST });
    await choose("Hide all steps");
    expect(screen.queryByRole("rowheader", { name: FIRST })).toBeNull();
  });

  it("fail in place with Try again, and the project stays expanded", async () => {
    const { user } = setup();
    server.use(
      http.get(
        "/api/v1/home/tasks",
        () =>
          HttpResponse.json(
            { error: { code: "SERVER", message: "Down" } },
            { status: 409 },
          ),
        { once: true },
      ),
    );
    await user.click(chevron("Roof"));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Down");
    expect(chevron("Roof")).toHaveAttribute("aria-expanded", "true");
    await user.click(within(alert).getByRole("button", { name: "Try again" }));
    await screen.findByRole("rowheader", { name: FIRST });
  });
});
