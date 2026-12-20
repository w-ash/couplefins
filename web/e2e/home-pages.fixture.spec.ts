/**
 * The real Home pages in the real shell, on the dev fixture route over its fake API: a
 * change shows where the reader is, a field is edited where it is read and nothing moves,
 * the list under an open panel keeps its params, a drag moves a row, and the shell's
 * widths. Each scenario's look, axe and baselines are checked by
 * `home-table.fixture.spec.ts`, which runs every scenario.
 *
 * Needs only Vite: `BROWSER=none pnpm dev`, or another port with E2E_BASE_URL.
 *   pnpm exec playwright test e2e/home-pages.fixture.spec.ts --project=laptop --project=wide --project=phone
 */
import { join } from "node:path";
import { expect, type Locator, type Page, test } from "@playwright/test";
import {
  blockingViolations,
  expectInPlace,
  expectStill,
  fakeHome,
  homeRow,
  moveOver,
  openRow,
  openScenario,
  recordPanel,
  rowTitles,
  type Step,
  startDrag,
  toast,
} from "./helpers";

const SHOTS = process.env.E2E_SHOTS;

/** Opens a scenario of the real shell and returns its list's pane. */
async function open(page: Page, name: string) {
  await openScenario(page, name);
  return page.locator("[data-home-pane]");
}

test.describe("the real Home pages", () => {
  test.skip(
    ({ isMobile }) => isMobile,
    "the phone's Home is its own package; below 768 px the table shows as it is",
  );

  test("pages: Done from a circle deep in the list, with a row open, shows in place", async ({
    page,
  }) => {
    const pane = await open(page, "home-tasks");
    await openRow(page, "Book a start date");
    const paneNode = await pane.elementHandle();
    const title = "Order cabinet handles";
    const target = homeRow(page, title);
    const above = homeRow(page, "Measure for the new counters");
    await target.evaluate((el) => el.scrollIntoView({ block: "center" }));
    // Deep in the list, with room below, so the row's leaving cannot pull the view.
    const room = await pane.evaluate((el) => ({
      top: el.scrollTop,
      below: el.scrollHeight - el.scrollTop - el.clientHeight,
    }));
    expect(room.top).toBeGreaterThan(400);
    expect(room.below).toBeGreaterThan(36);
    const circle = target.getByRole("button", { name: /^Mark done: / });
    await circle.focus();
    await expectInPlace(
      page,
      { scroller: pane, row: above, focus: "left", name: "Done" },
      {
        act: () => circle.press("Space"),
        done: async () => {
          await expect(target).toHaveCount(0);
          await expect(toast(page, `${title}: done`)).toBeVisible();
        },
      },
    );
    expect(await paneNode?.evaluate((el) => el.isConnected)).toBe(true);
  });

  test("pages: a header click under an open panel sorts the list, and the panel stays", async ({
    page,
  }) => {
    await open(page, "home-tasks-panel");
    const heading = recordPanel(page).getByRole("heading", { level: 2 });
    const titles = () =>
      page
        .locator("tbody")
        .first()
        .locator("th[scope=row]")
        .evaluateAll((ths) => ths.map((th) => th.textContent));
    await page.getByRole("button", { name: "Due", exact: true }).click();
    await expect(page.getByText("Sorted by Due ·")).toBeVisible();
    await expect
      .poll(async () => (await titles())[1])
      .toBe("Replace the smoke detectors");
    await expect(heading).toHaveText("Book a start date");
  });

  test("pages: opening and closing the panel keeps the pane's scroll", async ({
    page,
  }) => {
    const pane = await open(page, "home-tasks");
    await pane.evaluate((el) => el.scrollTo({ top: 400 }));
    const top = () => pane.evaluate((el) => el.scrollTop);
    const before = await top();
    expect(before).toBeGreaterThan(0);
    const shown = page
      .locator("tr[data-row-id]")
      .filter({ hasText: "Set up internet at the new place" });
    await shown.locator("td").last().click();
    await expect(recordPanel(page)).toBeVisible();
    expect(await top()).toBe(before);
    await recordPanel(page)
      .getByRole("button", { name: "Close details" })
      .click();
    await expect(recordPanel(page)).toHaveCount(0);
    expect(await top()).toBe(before);
  });

  test("pages: the sidebar folds to a rail beside a panel under 1600 px, and the pane keeps its room", async ({
    page,
  }, info) => {
    const wide = info.project.name === "wide";
    const sizes = async () =>
      page.evaluate(() => ({
        sidebar: document
          .querySelector('aside[aria-label="Main navigation"]')
          ?.getBoundingClientRect().width,
        content: (() => {
          const pane = document.querySelector("[data-home-pane]");
          return pane ? pane.clientWidth - 48 : null;
        })(),
        capped: [...document.querySelectorAll("main *")]
          .filter(
            (el) =>
              el.getClientRects().length > 0 &&
              getComputedStyle(el).maxWidth.endsWith("px"),
          )
          .map((el) => el.outerHTML.slice(0, 80)),
      }));
    await open(page, "home-tasks");
    expect(await sizes()).toEqual({
      sidebar: 224,
      content: wide ? 1608 : 1128,
      capped: [],
    });
    await openRow(page, "Book a start date");
    expect(await sizes()).toEqual({
      sidebar: wide ? 224 : 60,
      content: wide ? 1128 : 812,
      capped: [],
    });
  });

  test("pages: long notes fold to 10 lines with paragraphs apart, and Show less keeps the reader's place", async ({
    page,
  }, info) => {
    test.skip(info.project.name !== "laptop", "one width measures it");
    await openScenario(page, "tasks-panel-long-notes");
    const panel = recordPanel(page);
    const more = panel.getByRole("button", { name: "Show more" });
    const text = panel.locator(
      `[id="${await more.getAttribute("aria-controls")}"]`,
    );
    // The lines of text above the cut, each paragraph's in whole lines, and the gap.
    const measured = () =>
      text.evaluate((el) => {
        const line = Number.parseFloat(getComputedStyle(el).lineHeight);
        const end = el.getBoundingClientRect().top + el.clientHeight;
        const paragraphs = [...el.querySelectorAll("p")];
        const shown = paragraphs.map((p) => {
          const { top, bottom } = p.getBoundingClientRect();
          return Math.max(0, Math.min(end, bottom) - top) / line;
        });
        const [first, second] = paragraphs;
        return {
          lines: shown.reduce((sum, n) => sum + n, 0),
          whole: shown.every(Number.isInteger),
          gap:
            second.getBoundingClientRect().top -
            first.getBoundingClientRect().bottom,
        };
      });
    expect(await measured()).toEqual({ lines: 10, whole: true, gap: 16 });

    const scroller = panel.locator("div.overflow-y-auto");
    const box = text.locator("..");
    // The box's top below its scroller's.
    const topIn = () =>
      box.evaluate(
        (el) =>
          el.getBoundingClientRect().top -
          (el.closest(".overflow-y-auto")?.getBoundingClientRect().top ?? 0),
      );
    const less = panel.getByRole("button", { name: "Show less" });
    const scrollTop = () => scroller.evaluate((el) => el.scrollTop);

    // With its start in view, Show less moves nothing. A dispatched click scrolls nothing.
    await more.click();
    await scroller.evaluate((el) => el.scrollTo({ top: 200 }));
    expect(await topIn()).toBeGreaterThan(80);
    await less.dispatchEvent("click");
    await expect(more).toBeVisible();
    expect(await scrollTop()).toBe(200);

    // With its start gone above the view, Show less brings it back under the panel's
    // header, its title showing, and the focus stays on the button.
    await page.setViewportSize({ width: 1440, height: 500 });
    await more.click();
    await less.scrollIntoViewIfNeeded();
    expect(await topIn()).toBeLessThan(0);
    await less.click();
    expect(await topIn()).toBe(80);
    await expect(more).toBeFocused();
  });

  test("pages: a project's page is one scroller, its steps' header sticks, and it has the pane's room", async ({
    page,
  }, info) => {
    const wide = info.project.name === "wide";
    const pane = await open(page, "record-page-project");
    // Of the table's ancestors, only the pane scrolls.
    const scrollers = await page.locator("table").evaluate((table) => {
      const found: string[] = [];
      for (let el = table.parentElement; el; el = el.parentElement) {
        const y = getComputedStyle(el).overflowY;
        if (y === "auto" || y === "scroll") found.push(el.tagName);
      }
      return found.length;
    });
    expect(scrollers).toBe(1);
    expect(await pane.evaluate((el) => el.clientWidth - 48)).toBe(
      wide ? 1608 : 1128,
    );
    // Scrolled past the record's body, the steps' column header sits at the pane's
    // top; a short window gives the pane room to scroll.
    await page.setViewportSize({ width: wide ? 1920 : 1440, height: 500 });
    const head = page.locator("thead th").first();
    await pane.evaluate((el) => {
      const table = el.querySelector("table") as HTMLElement;
      el.scrollTop +=
        table.getBoundingClientRect().top - el.getBoundingClientRect().top + 40;
    });
    expect((await head.boundingBox())?.y).toBe((await pane.boundingBox())?.y);

    const withStep = await open(page, "record-page-project-step-open");
    expect(await withStep.evaluate((el) => el.clientWidth - 48)).toBe(
      wide ? 1128 : 812,
    );
  });
});

test.describe("moving a row by its grip", () => {
  test.skip(({ isMobile }) => isMobile, "the phone has no drag");

  /** A second-level group's header, by its words, under the phase's. */
  const priority = (page: Page, phase: string, label: string) =>
    page
      .locator("tbody", { has: page.getByRole("button", { name: phase }) })
      .locator("xpath=following-sibling::tbody")
      .locator("tr[data-group-key]", { hasText: new RegExp(`^${label}$`) })
      .first();
  const line = (page: Page) => page.locator("[data-drop-line]");
  /** The rows from `first`, as many as `count`. */
  const from = async (page: Page, first: string, count: number) => {
    const all = await rowTitles(page);
    return all.slice(all.indexOf(first), all.indexOf(first) + count);
  };

  test("drag: a project within its group", async ({ page }) => {
    await open(page, "home-projects");
    await startDrag(page, homeRow(page, "Move in"));
    await moveOver(page, homeRow(page, "Roof"), "upper");
    await page.mouse.up();
    await expect
      .poll(() => from(page, "Move in", 3))
      .toEqual(["Move in", "Roof", "Kitchen"]);
    await expect(toast(page, "Move in: moved")).toBeVisible();
    await expect(page.getByRole("button", { name: "Sort again" })).toHaveCount(
      0,
    );
    await page.getByRole("button", { name: "Undo" }).click();
    await expect(toast(page, "Move in: undone")).toBeVisible();
    await expect.poll(() => from(page, "Roof", 2)).toEqual(["Roof", "Move in"]);
  });

  test("drag: a project into another priority", async ({ page }) => {
    await open(page, "home-projects");
    await startDrag(page, homeRow(page, "Roof"));
    await moveOver(page, homeRow(page, "Kitchen"), "lower");
    await page.mouse.up();
    await expect
      .poll(() => from(page, "Kitchen", 3))
      .toEqual(["Kitchen", "Roof", "Utilities and accounts"]);
    await expect(toast(page, "Roof: Move-in · Should")).toBeVisible();
  });

  test("drag: a project onto an empty priority's header, which shows only then, and the rows hold still", async ({
    page,
  }) => {
    await open(page, "home-projects");
    const wont = priority(page, "Move-in", "Won't");
    await expect(wont).toHaveCount(0);
    const roof = homeRow(page, "Roof");
    const top = async () => (await roof.boundingBox())?.y;
    const before = await top();
    await startDrag(page, roof);
    await expect(wont).toBeVisible();
    expect(await top()).toBe(before);
    // An empty priority of another phase stays out.
    await expect(
      page.locator("tr[data-group-key]", { hasText: /^Won't$/ }),
    ).toHaveCount(1);
    await moveOver(page, wont, "middle");
    await expect(line(page)).toHaveCount(0);
    await page.mouse.up();
    await expect(toast(page, "Roof: Move-in · Won't")).toBeVisible();
    await expect
      .poll(() => from(page, "Paint the bedrooms", 2))
      .toEqual(["Paint the bedrooms", "Roof"]);
    // The drag over, no empty one shows.
    await expect(page.locator("tr[data-empty]")).toHaveCount(0);
  });

  for (const end of ["cancel", "drop"] as const) {
    test(`drag: at the foot of the list, no row moves as a drag starts, nor with its ${end}`, async ({
      page,
    }) => {
      // A pane that scrolls at every width, so the foot is where the browser clamps.
      await page.setViewportSize({ width: 1440, height: 700 });
      const pane = await open(page, "home-projects");
      await pane.evaluate((el) => el.scrollTo({ top: el.scrollHeight }));
      const scroll = () => pane.evaluate((el) => el.scrollTop);
      expect(await scroll()).toBeGreaterThan(100);
      // Solar has Year 1's empty Must above it.
      const solar = homeRow(page, "Solar");
      const top = async () => (await solar.boundingBox())?.y;
      const [at, scrolled] = [await top(), await scroll()];
      await startDrag(page, solar);
      await expect(page.locator("tr[data-empty]")).not.toHaveCount(0);
      expect(await top()).toBe(at);
      if (end === "cancel") {
        await page.keyboard.press("Escape");
        await page.mouse.up();
        await expect(page.locator("tr[data-empty]")).toHaveCount(0);
      } else {
        // Its own place, so the rows around it keep theirs.
        await moveOver(page, homeRow(page, "Garden beds"), "upper");
        await page.mouse.up();
        await expect(toast(page, "Solar: moved")).toBeVisible();
      }
      expect(await top()).toBe(at);
      expect(await scroll()).toBe(scrolled);
    });
  }

  test("drag: the words of a row that drags can be selected", async ({
    page,
  }) => {
    await open(page, "home-projects");
    const words = homeRow(page, "Roof").getByTitle("Book a start date");
    const box = await words.boundingBox();
    if (!box) throw new Error("no words");
    await page.mouse.move(box.x + 1, box.y + box.height / 2);
    await page.mouse.down();
    await page.mouse.move(box.x + 100, box.y + box.height / 2, { steps: 5 });
    await page.mouse.up();
    expect(
      await page.evaluate(() => window.getSelection()?.toString()),
    ).toContain("Book a");
  });

  test("drag: a step within its project", async ({ page }) => {
    await open(page, "projects-expanded");
    await startDrag(page, homeRow(page, "Move the car out of the driveway"));
    await moveOver(page, homeRow(page, "Tear off and replace"), "upper");
    await page.mouse.up();
    await expect
      .poll(() => from(page, "Book a start date", 3))
      .toEqual([
        "Book a start date",
        "Move the car out of the driveway",
        "Tear off and replace",
      ]);
    await expect(
      toast(page, "Move the car out of the driveway: moved"),
    ).toBeVisible();
  });

  test("drag: a step into another expanded project", async ({ page }) => {
    const pane = await open(page, "projects-expanded");
    const step = "Photograph the attic before work starts";
    await pane.evaluate((el) => el.scrollTo({ top: 300 }));
    await startDrag(page, homeRow(page, step));
    await moveOver(
      page,
      homeRow(page, "Measure for the new counters"),
      "upper",
    );
    await page.mouse.up();
    await expect(toast(page, `${step}: Kitchen`)).toBeVisible();
    await expect
      .poll(() => from(page, "Fix the drip under the kitchen sink", 3))
      .toEqual([
        "Fix the drip under the kitchen sink",
        step,
        "Measure for the new counters",
      ]);
    await expect(homeRow(page, step)).toHaveCount(1);
  });

  test("drag: a step onto a collapsed project's row", async ({ page }) => {
    await open(page, "projects-expanded");
    const step = "Photograph the attic before work starts";
    const project = homeRow(page, "Move in");
    await startDrag(page, homeRow(page, step));
    await moveOver(page, project, "middle");
    await expect(project).toHaveCSS("outline-width", "2px");
    // The ring is whole: no cell is painted over its left end.
    await expect(project.locator("td").first()).toHaveCSS("position", "static");
    await page.mouse.up();
    await expect(toast(page, `${step}: Move in`)).toBeVisible();
    await expect(homeRow(page, step)).toHaveCount(0);
    await page.getByRole("button", { name: "Steps: Move in" }).click();
    await expect
      .poll(() => from(page, "Label every box by room", 2))
      .toEqual(["Label every box by room", step]);
  });

  test("drag: Escape cancels, and nothing is sent", async ({ page }) => {
    await open(page, "home-projects");
    const before = await rowTitles(page);
    await page.evaluate(() => {
      const w = window as unknown as { writes: string[] };
      w.writes = [];
      const real = window.fetch;
      window.fetch = (input, init) => {
        if (init?.method === "POST") w.writes.push(String(input));
        return real(input, init);
      };
    });
    const roof = homeRow(page, "Roof");
    await startDrag(page, roof);
    await moveOver(page, homeRow(page, "Utilities and accounts"), "lower");
    await expect(line(page)).toBeVisible();
    await page.keyboard.press("Escape");
    await page.mouse.up();
    await expect(line(page)).toHaveCount(0);
    await expect(roof).toHaveCSS("opacity", "1");
    await expect(
      page.getByRole("status").filter({ hasText: "Roof: not moved" }),
    ).toBeAttached();
    expect(await rowTitles(page)).toEqual(before);
    expect(
      await page.evaluate(
        () => (window as unknown as { writes: string[] }).writes,
      ),
    ).toEqual([]);
  });

  test("keys: focus goes back with the row as the Undo key takes it to its old group", async ({
    page,
  }) => {
    await open(page, "home-projects");
    const kitchen = homeRow(page, "Kitchen").getByRole("link");
    await kitchen.focus();
    await page.keyboard.press("Alt+ArrowUp");
    await expect(toast(page, "Kitchen: Move-in · Must")).toBeVisible();
    await expect(kitchen).toBeFocused();
    await page.keyboard.press("ControlOrMeta+z");
    await expect(toast(page, "Kitchen: undone")).toBeVisible();
    await expect
      .poll(() => from(page, "Move in", 2))
      .toEqual(["Move in", "Kitchen"]);
    await expect(kitchen).toBeFocused();
  });

  test("keys: Alt+Down twice on the grip moves the row twice and opens no menu", async ({
    page,
  }) => {
    await open(page, "home-projects");
    const grip = homeRow(page, "Roof").getByRole("button", { name: /^Move / });
    await grip.focus();
    await page.keyboard.press("Alt+ArrowDown");
    expect(await from(page, "Move in", 2)).toEqual(["Move in", "Roof"]);
    await page.keyboard.press("Alt+ArrowDown");
    // Past Move in, then first in Should.
    expect(await from(page, "Move in", 3)).toEqual([
      "Move in",
      "Roof",
      "Kitchen",
    ]);
    await expect(page.getByRole("menu")).toHaveCount(0);
    await expect(grip).toBeFocused();
    await expect(toast(page, "Roof: Move-in · Should")).toBeVisible();
  });

  test("menu: Move to… opens in the grip's popover, and focus follows a step to another expanded project", async ({
    page,
  }) => {
    await open(page, "projects-expanded");
    const step = "Tear off and replace";
    const grip = homeRow(page, step).getByRole("button", { name: /^Move / });
    await grip.focus();
    await page.keyboard.press("Enter");
    await page.getByRole("menuitem", { name: "Move to…" }).click();
    const picker = page.getByRole("dialog", { name: `Move ${step} to` });
    await expect(picker.getByRole("combobox")).toBeFocused();
    // Escape closes it at once, with focus on the grip.
    await page.keyboard.press("Escape");
    await expect(picker).toHaveCount(0);
    await expect(grip).toBeFocused();

    await page.keyboard.press("Enter");
    await page.getByRole("menuitem", { name: "Move to…" }).click();
    await expect(picker.getByRole("option", { name: "Kitchen" })).toBeVisible();
    await page.keyboard.type("kit");
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("Enter");
    await expect(toast(page, `${step}: Kitchen`)).toBeVisible();
    await expect(homeRow(page, step)).toHaveCount(1);
    await expect
      .poll(() => from(page, "Replace the range hood filter", 2))
      .toEqual(["Replace the range hood filter", step]);
    await expect(grip).toBeFocused();
    await expect(grip).toBeInViewport();
  });

  /** Each drag held over its target: what it shows, its shots and axe, light and dark. */
  const HELD = {
    "projects-dragging": {
      scenario: "projects-expanded",
      scroll: 150,
      row: "Roof",
      over: "Kitchen",
      part: "upper",
      mark: 6,
    },
    "projects-dragging-step": {
      scenario: "projects-expanded",
      scroll: 0,
      row: "Photograph the attic before work starts",
      over: "Tear off and replace",
      part: "lower",
      mark: 30,
    },
    "tasks-dragging": {
      scenario: "home-tasks",
      scroll: 200,
      row: "Book movers",
      over: "Tear off and replace",
      // The done step after it has no place of its own, so it stays with it.
      end: "Get three roof quotes",
      part: "lower",
      mark: 6,
    },
  } as const;
  for (const [name, held] of Object.entries(HELD)) {
    for (const scheme of ["light", "dark"] as const) {
      test(`drag: ${name} ${scheme}: the source fades where it is, and the line is at the slot`, async ({
        page,
      }, info) => {
        await openScenario(page, held.scenario, scheme);
        // The target clear of the auto-scroll zone at the pane's foot.
        await page.locator("[data-home-pane]").evaluate((el, top) => {
          el.scrollTop = top;
        }, held.scroll);
        const source = homeRow(page, held.row);
        const target = homeRow(page, held.over);
        await startDrag(page, source);
        await moveOver(page, target, held.part);
        await expect(source).toHaveCSS("opacity", "0.4");
        const at = await line(page).boundingBox();
        const row = await homeRow(
          page,
          "end" in held ? held.end : held.over,
        ).boundingBox();
        if (!at || !row) throw new Error("no line or no target");
        expect(at.y + at.height / 2).toBe(
          held.part === "upper" ? row.y : row.y + row.height,
        );
        expect(at.x - row.x).toBe(held.mark);
        expect(at.x + at.width).toBe(row.x + row.width);
        if (name === "projects-dragging") {
          // Its steps and their Add row go with it.
          const block = page.locator(
            `tr[data-under="${await source.getAttribute("data-row-id")}"]`,
          );
          for (const opacity of await block.evaluateAll((rows) =>
            rows.map((r) => getComputedStyle(r).opacity),
          )) {
            expect(opacity).toBe("0.4");
          }
          expect(await block.count()).toBeGreaterThan(1);
        }
        expect(await blockingViolations(page), "accessibility").toEqual([]);
        if (SHOTS) {
          await page.screenshot({
            path: join(SHOTS, `${name}-${info.project.name}-${scheme}.png`),
          });
        }
        await page.keyboard.press("Escape");
        await page.mouse.up();
      });
    }
  }

  for (const scheme of ["light", "dark"] as const) {
    test(`drag: projects-empty-group ${scheme}: the header a drop would go in is ringed`, async ({
      page,
    }, info) => {
      await openScenario(page, "home-projects", scheme);
      await startDrag(page, homeRow(page, "Roof"));
      const header = priority(page, "Move-in", "Won't");
      await moveOver(page, header, "middle");
      await expect(header.locator("th")).toHaveCSS("outline-width", "2px");
      await expect(line(page)).toHaveCount(0);
      expect(await blockingViolations(page), "accessibility").toEqual([]);
      if (SHOTS) {
        await page.screenshot({
          path: join(
            SHOTS,
            `projects-empty-group-${info.project.name}-${scheme}.png`,
          ),
        });
      }
      await page.keyboard.press("Escape");
      await page.mouse.up();
    });
  }
});

test.describe("editing where you read", () => {
  test.skip(
    ({ isMobile }) => isMobile,
    "the phone's editors are its own spec's",
  );

  /** The task edited in the table: in the first screen, with a date. */
  const GUTTERS = "Clear the gutters before the crew arrives";
  const TITLE = "Book a start date";
  const REFUSAL = "The server said no";

  /** The button that edits `label` of the record `title`, in `root`. */
  const editor = (root: Page | Locator, label: string, title: string) =>
    root.getByRole("button", {
      name: `Change ${label}: ${title}`,
      exact: true,
    });
  const field = (root: Page | Locator, name: string | RegExp) =>
    root.getByRole("textbox", { name, exact: true });
  /** The open layer: a menu, a list to search or a date. */
  const layer = (page: Page) =>
    page.locator("body > [role=menu], body > [role=dialog]");

  /**
   * The steps of a pick, with `answer` the presses that make it: Escape, a save, its
   * Undo, and a refusal of `value`. The old words stand but while it is saved.
   */
  function picks(
    page: Page,
    cell: Locator,
    {
      answer,
      was,
      now,
      value,
      title,
      said,
    }: {
      answer: () => Promise<unknown>;
      was: string | RegExp;
      now: string | RegExp;
      value: string;
      title: string;
      said: string;
    },
  ): Step[] {
    const button = cell.locator("[aria-haspopup]");
    /** A place in the button that a link, however long, leaves free. */
    const free = async () => {
      const box = await button.boundingBox();
      return { x: (box?.width ?? 0) - 12, y: (box?.height ?? 0) / 2 };
    };
    const open: Step = [
      "open",
      async () => {
        await button.click({ position: await free() });
        await expect(layer(page)).toBeVisible();
      },
    ];
    return [
      ["hover", async () => button.hover({ position: await free() })],
      open,
      [
        "Escape",
        async () => {
          await page.keyboard.press("Escape");
          await expect(layer(page)).toHaveCount(0);
          await expect(button).toBeFocused();
        },
      ],
      ["hold the answers", () => fakeHome.slow(page, 300)],
      open,
      [
        "pick",
        async () => {
          await answer();
          await expect(layer(page)).toHaveCount(0);
          await expect(button).toBeFocused();
          await expect(button).toHaveAttribute("aria-busy", "true");
          await expect(cell).toHaveText(was);
        },
      ],
      [
        "saved",
        async () => {
          await expect(toast(page, said)).toBeVisible();
          await expect(cell).toHaveText(now);
          await expect(button).toBeFocused();
        },
      ],
      [
        "Undo",
        async () => {
          await page.keyboard.press("ControlOrMeta+z");
          await expect(toast(page, `${title}: undone`)).toBeVisible();
          await expect(cell).toHaveText(was);
          await expect(button).toBeFocused();
        },
      ],
      ["have it refused", () => fakeHome.refuse(page, value, REFUSAL)],
      open,
      [
        "refused",
        async () => {
          await answer();
          await expect(toast(page, `${title}: ${REFUSAL}`)).toBeVisible();
          await expect(page.getByRole("button", { name: "Undo" })).toHaveCount(
            0,
          );
          await expect(cell).toHaveText(was);
          await expect(button).toBeFocused();
        },
      ],
    ];
  }

  /** Picks the day by its button, then answers why where the date asks. */
  const day = (page: Page, date: string, why?: string) => async () => {
    await layer(page).locator(`[data-day="${date}"] button`).click();
    if (why === undefined) return;
    await expect(field(layer(page), "Why (needed)")).toBeFocused();
    await page.keyboard.type(why);
    await page.keyboard.press("Enter");
  };
  /** Types in the search list and picks the first match. */
  const find = (page: Page, words: string, option: string) => async () => {
    await expect(layer(page).getByRole("combobox")).toBeFocused();
    await page.keyboard.type(words);
    await expect(
      layer(page).getByRole("option", { name: option }),
    ).toBeVisible();
    await page.keyboard.press("Enter");
  };
  const item = (page: Page, name: string) => () =>
    layer(page).getByRole("menuitemradio", { name, exact: true }).click();

  /** The cell under the column `label`, of the row titled `title`. */
  async function cellOf(page: Page, title: string, label: string) {
    return homeRow(page, title)
      .locator("td")
      .filter({ has: editor(page, label, title) });
  }

  /** Presses `name` in the toolbar's `menu`. */
  const choose = async (page: Page, menu: string, name: string) => {
    await page.getByRole("button", { name: menu }).first().click();
    await layer(page).getByText(name, { exact: true }).click();
  };

  const TABLE = {
    status: {
      scenario: "home-tasks",
      title: GUTTERS,
      label: "Status",
      answer: (page: Page) => item(page, "On hold"),
      was: "Ready",
      now: "On hold",
      value: "on_hold",
      said: "On hold",
    },
    who: {
      scenario: "home-tasks",
      title: GUTTERS,
      label: "Who",
      answer: (page: Page) => find(page, "oak", "Oak Fence Co"),
      was: /Alice$/,
      now: /Oak Fence Co · Fencing$/,
      value: "",
      said: "Oak Fence Co",
    },
    "a date with a why": {
      scenario: "home-tasks",
      title: GUTTERS,
      label: "Due",
      answer: (page: Page) => day(page, "2026-12-22", "The crew asked"),
      was: "Dec 19",
      now: "Dec 22",
      value: "2026-12-22",
      said: "Dec 22",
    },
    owner: {
      scenario: "home-projects",
      title: "Roof",
      label: "Who",
      answer: (page: Page) => item(page, "Alice"),
      was: /Bob$/,
      now: /Alice$/,
      value: "",
      said: "Alice",
    },
    // Grouped by kind, the list has no Kind column.
    "a firm's kind": {
      scenario: "home-people",
      before: (page: Page) => choose(page, "Group", "None"),
      title: "Summit Roofing",
      label: "Kind",
      answer: (page: Page) => item(page, "Agency"),
      was: "Firm",
      now: "Agency",
      value: "agency",
      said: "Agency",
    },
    "who a firm is reached by": {
      scenario: "home-people",
      before: async (page: Page) => {
        // A wide pane has room for it as it is.
        if (
          await page.getByRole("columnheader", { name: "Reach by" }).isVisible()
        )
          return;
        await choose(page, "Columns", "Reach by");
        await page.keyboard.press("Escape");
      },
      title: "Summit Roofing",
      label: "Reach by",
      answer: (page: Page) => find(page, "oak", "Oak Fence Co"),
      was: "",
      now: "Oak Fence Co",
      value: "",
      said: "Oak Fence Co",
    },
    "a date with no source": {
      scenario: "home-projects",
      title: "Roof",
      label: "Due",
      answer: (page: Page) => day(page, "2027-02-24", "The crew asked"),
      was: "Feb 20",
      now: "Feb 24",
      value: "2027-02-24",
      said: "Feb 24",
    },
  } as const;
  for (const [name, edit] of Object.entries(TABLE)) {
    test(`table: ${name} is edited in its cell, and nothing moves`, async ({
      page,
    }) => {
      await open(page, edit.scenario);
      if ("before" in edit) await edit.before(page);
      const cell = await cellOf(page, edit.title, edit.label);
      // Who's refused value is the id its pick sends.
      const value =
        edit.value ||
        (edit.label === "Who" && edit.scenario === "home-projects"
          ? "00000000-0000-4000-8000-00000000000a"
          : await partyValue(page, "Oak Fence Co"));
      await expectStill(
        page,
        cell,
        picks(page, cell, {
          ...edit,
          answer: edit.answer(page),
          value,
          said: `${edit.title}: ${edit.said}`,
        }),
      );
    });
  }

  /** The id of a party, as the pickers send it. */
  const partyValue = (page: Page, name: string) =>
    page.evaluate(async (name) => {
      const read = await (await fetch("/api/v1/home/pickers")).json();
      return read.parties.find((p: { label: string }) => p.label === name)
        .value;
    }, name);

  test("table: a first date saves on a day once its source is there", async ({
    page,
  }) => {
    await open(page, "home-tasks");
    const title = "Insulate the attic while the roof is open";
    const cell = await cellOf(page, title, "Due");
    await expectStill(page, cell, [
      ["open", () => cell.getByRole("button").click()],
      [
        "a day goes to the empty source",
        async () => {
          await day(page, "2026-12-22")();
          await expect(field(layer(page), "Source")).toBeFocused();
          await expect(field(layer(page), "Why (needed)")).toHaveCount(0);
        },
      ],
      ["type", () => page.keyboard.type("Email")],
      [
        "leaving saves what is whole",
        async () => {
          await page.getByRole("heading", { level: 1 }).click();
          await expect(toast(page, `${title}: Dec 22`)).toBeVisible();
          await expect(cell).toHaveText("Dec 22");
        },
      ],
    ]);
  });

  test("table: leaving a date with no why says it is not saved, and Escape with one says nothing", async ({
    page,
  }) => {
    await open(page, "home-tasks");
    const cell = await cellOf(page, GUTTERS, "Due");
    const button = cell.getByRole("button");
    const refusal = toast(page, `${GUTTERS}: Due not saved: Why missing`);
    await button.click();
    // Typing replaces the date, which is taken as the app shows it.
    await page.keyboard.type("Dec 22");
    await page.keyboard.press("Enter");
    await expect(field(layer(page), "Due")).toHaveValue("2026-12-22");
    await expect(field(layer(page), "Why (needed)")).toBeFocused();
    await page.getByRole("heading", { level: 1 }).click();
    await expect(layer(page)).toHaveCount(0);
    await expect(refusal).toBeVisible();
    await expect(page.getByRole("button", { name: "Undo" })).toHaveCount(0);
    await page.getByRole("button", { name: "Close", exact: true }).click();
    await button.click();
    await day(page, "2026-12-22")();
    await expect(field(layer(page), "Why (needed)")).toBeFocused();
    await page.keyboard.type("The crew asked");
    await page.keyboard.press("Escape");
    await expect(layer(page)).toHaveCount(0);
    await expect(button).toBeFocused();
    await expect(cell).toHaveText("Dec 19");
    await expect(refusal).toHaveCount(0);
    expect(await fakeHome.writes(page)).toEqual([]);
  });

  test("a list to search is as tall as its choices at opening, from the top, and stays so as they narrow", async ({
    page,
  }) => {
    await open(page, "home-tasks-panel");
    const list = layer(page).getByRole("listbox");
    const room = () =>
      list.evaluate((el) => [
        el.clientHeight,
        el.scrollTop,
        (el.lastElementChild?.getBoundingClientRect().bottom ?? 0) -
          el.getBoundingClientRect().bottom,
      ]);
    await editor(recordPanel(page), "Project", TITLE).click();
    await expect(list.getByRole("option", { name: "Roof" })).toBeVisible();
    const [height, , below] = await room();
    expect(Math.abs(below)).toBeLessThanOrEqual(8);
    await page.keyboard.type("kit");
    await expect(list.getByRole("option")).toHaveCount(1);
    expect((await room())[0]).toBe(height);
    await page.keyboard.press("Escape");
    await editor(recordPanel(page), "Who", TITLE).press("Enter");
    await expect(list.getByRole("option", { name: "No one" })).toBeInViewport();
    expect((await room())[1]).toBe(0);
  });

  test("panel: a field with a link has the same box and hand as the others, and its link its own press", async ({
    page,
  }) => {
    await open(page, "home-tasks-panel");
    const panel = recordPanel(page);
    const boxes: (number | undefined)[][] = [];
    for (const label of ["Who", "Project", "Due", "Waits on"]) {
      const button = editor(panel, label, TITLE);
      await expect(button).toHaveCSS("cursor", "pointer");
      const box = await button.boundingBox();
      boxes.push([box?.x, box?.width]);
    }
    expect(boxes).toEqual(boxes.map(() => boxes[0]));
    // However narrow the panel, its link leaves the end of the box to the editor.
    const [x = 0, width = 0] = boxes[0];
    const link = fact(panel, "Who").getByRole("link");
    await link.evaluate((el) => {
      el.textContent = "Northern Standing Seam and Flashing Company".repeat(3);
    });
    const end = await link.boundingBox();
    expect((end?.x ?? 0) + (end?.width ?? 0)).toBeLessThan(x + width - 24);
    await fact(panel, "Project").getByRole("link", { name: "Roof" }).click();
    await expect(panel.getByRole("heading", { level: 2 })).toHaveText("Roof");
  });

  test("panel: Escape in a menu closes the menu, and the panel stays", async ({
    page,
  }) => {
    await open(page, "home-tasks-panel");
    const panel = recordPanel(page);
    const status = editor(panel, "Status", TITLE);
    await status.click();
    await expect(layer(page)).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(layer(page)).toHaveCount(0);
    await expect(panel).toBeVisible();
    await expect(status).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(panel).toHaveCount(0);
  });

  /** The field of the record `root` shows, by its label. */
  const fact = (root: Page | Locator, label: string) =>
    root
      .locator("dt", {
        hasText: new RegExp(`^${label.replace(/[()]/g, "\\$&")}$`),
      })
      .locator("xpath=following-sibling::dd");

  const FRAMES = {
    panel: {
      scenario: "home-tasks-panel",
      title: TITLE,
      root: (page: Page): Page | Locator => recordPanel(page),
      fields: {
        Who: {
          answer: (page: Page) => find(page, "oak", "Oak Fence Co"),
          was: /Summit Roofing · Roofing$/,
          now: /Oak Fence Co · Fencing$/,
          value: "Oak Fence Co",
          said: "Oak Fence Co",
        },
        Project: {
          answer: (page: Page) => find(page, "kit", "Kitchen"),
          was: "Roof",
          now: "Kitchen",
          value: null,
          said: "Kitchen",
        },
        Due: {
          answer: (page: Page) => day(page, "2026-12-22", "They called"),
          was: "Dec 9 · Plan",
          now: "Dec 22 · Plan",
          value: "2026-12-22",
          said: "Dec 22",
        },
        Expected: {
          answer: (page: Page) => day(page, "2026-12-22", "They called"),
          was: "Dec 16",
          now: "Dec 22",
          value: "2026-12-22",
          said: "Dec 22",
        },
      },
    },
    page: {
      scenario: "record-page-project",
      title: "Roof",
      root: (page: Page): Page | Locator => page.locator("main"),
      fields: {
        Who: {
          answer: (page: Page) => item(page, "Alice"),
          was: /Bob$/,
          now: /Alice$/,
          value: null,
          said: "Alice",
        },
        Phase: {
          answer: (page: Page) => item(page, "Close"),
          was: "Move-in",
          now: "Close",
          value: null,
          said: "Close",
        },
        Priority: {
          answer: (page: Page) => item(page, "Should"),
          was: "Must",
          now: "Should",
          value: "should",
          said: "Should",
        },
        Due: {
          answer: (page: Page) => day(page, "2027-02-24", "They called"),
          was: "Feb 20",
          now: "Feb 24",
          value: "2027-02-24",
          said: "Feb 24",
        },
      },
    },
    "a task's page": {
      scenario: "record-page-task",
      title: TITLE,
      root: (page: Page): Page | Locator => page,
      fields: {
        Who: {
          answer: (page: Page) => find(page, "oak", "Oak Fence Co"),
          was: /Summit Roofing · Roofing$/,
          now: /Oak Fence Co · Fencing$/,
          value: "Oak Fence Co",
          said: "Oak Fence Co",
        },
        "Waits on": {
          answer: (page: Page) => find(page, "oak", "Oak Fence Co"),
          was: /Summit Roofing$/,
          now: /Oak Fence Co$/,
          value: "Oak Fence Co",
          said: "Oak Fence Co",
        },
      },
    },
    "a firm's page": {
      scenario: "record-page-party",
      title: "Summit Roofing",
      root: (page: Page): Page | Locator => page,
      fields: {
        Kind: {
          answer: (page: Page) => item(page, "Agency"),
          was: "Firm",
          now: "Agency",
          value: "agency",
          said: "Agency",
        },
        "Reach by": {
          answer: (page: Page) => find(page, "oak", "Oak Fence Co"),
          was: /Larkspur Painting$/,
          now: /Oak Fence Co$/,
          value: "Oak Fence Co",
          said: "Oak Fence Co",
        },
      },
    },
    "a place's page": {
      scenario: "record-page-place",
      title: "Roof",
      root: (page: Page): Page | Locator => page,
      fields: {
        "Part of": {
          answer: (page: Page) => find(page, "gar", "Garage"),
          was: "Whole house",
          now: "Garage",
          value: null,
          said: "Garage",
        },
      },
    },
    "a decision's page": {
      scenario: "record-page-decision",
      title: "Which shingles go on the roof?",
      root: (page: Page): Page | Locator => page.locator("main"),
      fields: {
        Owner: {
          answer: (page: Page) => item(page, "Alice"),
          was: /Bob$/,
          now: /Alice$/,
          value: null,
          said: "Alice",
        },
      },
    },
  } as const;
  /** A page's widths, where its facts share their rows otherwise: the project's, and two narrower. */
  const PAGE_WIDTHS = [null, 1280, 1366];
  for (const [frame, { scenario, title, root, fields }] of Object.entries(
    FRAMES,
  )) {
    const cases = Object.entries(fields).flatMap(([label, edit]) =>
      (frame === "panel" ? [null] : PAGE_WIDTHS).map(
        (width) => [label, edit, width] as const,
      ),
    );
    for (const [label, edit, width] of cases) {
      test(`${frame}${width ? ` at ${width} px` : ""}: ${label} is edited in its field, and nothing moves`, async ({
        page,
      }, { project }) => {
        test.skip(
          width !== null && project.name !== "laptop",
          "a width of its own",
        );
        if (width) await page.setViewportSize({ width, height: 900 });
        await open(page, scenario);
        const cell = fact(root(page), label);
        const steps = picks(page, cell, {
          ...edit,
          answer: edit.answer(page),
          value:
            edit.value === "Oak Fence Co"
              ? await partyValue(page, "Oak Fence Co")
              : (edit.value ?? ""),
          title,
          said: `${title}: ${edit.said}`,
        });
        // The house cannot refuse an id it does not name.
        await expectStill(
          page,
          cell,
          edit.value === null ? steps.slice(0, -3) : steps,
        );
      });
    }
  }

  test("panel: the status is edited on its badge, and the header stays", async ({
    page,
  }) => {
    await open(page, "home-tasks-panel");
    // The badge and the button over it.
    const cell = editor(recordPanel(page), "Status", TITLE).locator("../..");
    const steps = picks(page, cell, {
      answer: item(page, "On hold"),
      was: "Late",
      now: "On hold",
      value: "on_hold",
      title: TITLE,
      said: `${TITLE}: On hold`,
    });
    // Saved, the badge is as wide as its new words, and its row holds them.
    const saved = steps.findIndex(([name]) => name === "saved");
    await expectStill(page, cell, steps.slice(0, saved));
    await expectStill(page, cell.locator(".."), steps.slice(saved));
  });

  for (const width of PAGE_WIDTHS) {
    test(`page${width ? ` at ${width} px` : ""}: the status is edited beside its flag, and nothing moves`, async ({
      page,
    }, { project }) => {
      test.skip(
        width !== null && project.name !== "laptop",
        "a width of its own",
      );
      if (width) await page.setViewportSize({ width, height: 900 });
      await open(page, "record-page-task");
      const badge = editor(page, "Status", TITLE).locator("../..");
      const flag = page.getByText("Reply overdue");
      const place = await flag.boundingBox();
      const steps = picks(page, badge, {
        answer: item(page, "On hold"),
        was: "Late",
        now: "On hold",
        value: "on_hold",
        title: TITLE,
        said: `${TITLE}: On hold`,
      });
      await expectStill(
        page,
        badge.locator(".."),
        steps.map(([name, act]) => [
          name,
          async () => {
            await act();
            expect(await flag.boundingBox(), name).toEqual(place);
          },
        ]),
      );
    });
  }

  test("page: a status that stops being edited leaves the facts under it in place", async ({
    page,
  }) => {
    await open(page, "record-page-decision");
    const status = editor(page, "Status", "Which shingles go on the roof?");
    await expect(status).toBeVisible();
    const who = fact(page, "Who");
    const before = await who.boundingBox();
    await fakeHome.change(page, "00000000-0000-4000-8000-000000000003", {
      status: "decided",
    });
    await expect(status).toHaveCount(0);
    expect(await who.boundingBox()).toEqual(before);
  });

  /** The steps of a text: focus by a press in its words, type, save, Undo, refuse, Escape. */
  function types(
    page: Page,
    box: Locator,
    {
      title,
      said,
      save = "Enter",
    }: { title: string; said: string; save?: string },
  ): Step[] {
    const input = box.locator("textarea");
    let stored = "";
    return [
      [
        "hover",
        async () => {
          stored = await input.inputValue();
          await box.hover({ position: { x: 14, y: 12 } });
        },
      ],
      [
        "press",
        async () => {
          await page.mouse.down();
          await page.mouse.up();
          await expect(input).toBeFocused();
        },
      ],
      ["type", () => page.keyboard.type("so")],
      [
        "Escape restores",
        async () => {
          const typed = await input.inputValue();
          await page.keyboard.press("Escape");
          await expect(input).not.toHaveValue(typed);
          await expect(input).toBeFocused();
        },
      ],
      ["hold the answers", () => fakeHome.slow(page, 300)],
      ["type again", () => page.keyboard.type("so")],
      [
        "save",
        async () => {
          await page.keyboard.press(save);
          await expect(input).toHaveAttribute("readonly", "");
        },
      ],
      [
        "saved",
        async () => {
          await expect(toast(page, said)).toBeVisible();
          await expect(input).toBeFocused();
          await expect(input).not.toHaveAttribute("readonly", "");
        },
      ],
      [
        "Undo",
        async () => {
          // With nothing typed since, the key is the toast's, not the field's.
          await page.keyboard.press("ControlOrMeta+z");
          await expect(toast(page, `${title}: undone`)).toBeVisible();
          await expect(input).toHaveValue(stored);
          await expect(input).toBeFocused();
        },
      ],
      [
        "leaving sends nothing more",
        async () => {
          await input.blur();
          expect(await fakeHome.writes(page)).toHaveLength(2);
        },
      ],
    ];
  }

  const TEXTS = {
    "panel: the title": {
      scenario: "home-tasks-panel",
      name: /^Rename: /,
      title: TITLE,
      said: ": renamed",
      save: "Enter",
    },
    "page: the title": {
      scenario: "record-page-project",
      name: /^Rename: /,
      title: "Roof",
      said: ": renamed",
      save: "Enter",
    },
    "panel: the notes": {
      scenario: "home-tasks-panel",
      name: `Change Notes: ${TITLE}`,
      title: TITLE,
      said: `${TITLE}: Notes saved`,
      save: "ControlOrMeta+Enter",
    },
    "page: the notes": {
      scenario: "record-page-project",
      name: "Change Notes: Roof",
      title: "Roof",
      said: "Roof: Notes saved",
      save: "ControlOrMeta+Enter",
    },
    "panel: a text field": {
      scenario: "home-tasks-panel",
      name: `Change Lead time (days): ${TITLE}`,
      title: TITLE,
      said: `${TITLE}: Lead time (days) saved`,
      save: "Enter",
    },
    "table: a firm's trade": {
      scenario: "home-people",
      name: "Change Trade: Summit Roofing",
      title: "Summit Roofing",
      said: "Summit Roofing: Trade saved",
      save: "Enter",
    },
    "panel: a firm's name": {
      scenario: "home-people",
      // One with no other names after its own in the row behind, which a rename moves.
      before: async (page: Page) => {
        await openRow(page, "Pine Street Plumbing");
        // The panel opening refits the columns.
        const head = page.getByRole("columnheader", { name: "Waiting" });
        const at = async () => JSON.stringify(await head.boundingBox());
        await expect
          .poll(async () => {
            const before = await at();
            await page.waitForTimeout(100);
            return (await at()) === before;
          })
          .toBe(true);
      },
      name: /^Rename: /,
      title: "Pine Street Plumbing",
      said: ": renamed",
      save: "Enter",
    },
    "page: a firm's other names": {
      scenario: "record-page-party",
      name: "Change Other names: Summit Roofing",
      title: "Summit Roofing",
      said: "Summit Roofing: Other names saved",
      save: "Enter",
    },
    "page: a firm's license": {
      scenario: "record-page-party",
      name: "Change License: Summit Roofing",
      title: "Summit Roofing",
      said: "Summit Roofing: License saved",
      save: "Enter",
    },
    "page: a place's area": {
      scenario: "record-page-place",
      name: "Change Area: Roof",
      title: "Roof",
      said: "Roof: Area saved",
      save: "Enter",
    },
  } as const;
  for (const [name, text] of Object.entries(TEXTS)) {
    test(`${name}: edited where it is read, and nothing moves`, async ({
      page,
    }) => {
      await open(page, text.scenario);
      if ("before" in text) await text.before(page);
      const own = page
        .locator("div.relative")
        .filter({ has: field(page, text.name) })
        .last();
      await expectStill(page, own, types(page, own, text));
    });
  }

  test("a refused text stays in its ring till Escape, and nothing moves", async ({
    page,
  }) => {
    await open(page, "home-tasks-panel");
    const name = `Change Lead time (days): ${TITLE}`;
    const input = field(page, name);
    const box = input.locator("..");
    await fakeHome.refuse(page, "soon", REFUSAL);
    await expectStill(page, box, [
      ["focus", () => input.focus()],
      ["type", () => input.fill("soon")],
      [
        "refused",
        async () => {
          await page.keyboard.press("Tab");
          await expect(toast(page, `${TITLE}: ${REFUSAL}`)).toBeVisible();
          await expect(input).toHaveValue("soon");
          await expect(input).toHaveAttribute("aria-invalid", "true");
        },
      ],
      [
        "Escape",
        async () => {
          await input.focus();
          await page.keyboard.press("Escape");
          await expect(input).toHaveValue("14");
          await expect(input).not.toHaveAttribute("aria-invalid", "true");
        },
      ],
    ]);
  });

  test("table: a long text in a cell stays one line as it is typed", async ({
    page,
  }) => {
    await open(page, "home-people");
    const input = field(page, "Change Trade: Summit Roofing");
    const cell = input.locator("xpath=ancestor::td");
    await expectStill(page, cell, [
      ["focus", () => input.click()],
      [
        "type past the cell",
        () => page.keyboard.type(" and gutters, flashing and every skylight"),
      ],
      ["Escape", () => page.keyboard.press("Escape")],
    ]);
  });

  for (const [name, scenario, label] of [
    ["a group's", "tasks-add", "Add task"],
    ["a project's steps'", "projects-add-steps", "Add decision"],
    ["a panel's steps'", "panel-add", "Add task"],
    ["a place's", "home-places", "Add place"],
  ] as const) {
    test(`${name} Add row is the field, and nothing moves from focus to Escape`, async ({
      page,
    }) => {
      await open(page, scenario);
      const root = scenario === "panel-add" ? recordPanel(page) : page;
      const add = field(root, label).first();
      await add.evaluate((el) => {
        el.scrollIntoView({ block: "center" });
        el.blur();
      });
      await add.fill("");
      await add.blur();
      await expectStill(page, add.locator(".."), [
        ["hover", () => add.hover()],
        ["focus", () => add.click()],
        ["type", () => page.keyboard.type("Order the tiles")],
        [
          "leave",
          async () => {
            await page.keyboard.press("Tab");
            await expect(add).toHaveValue("Order the tiles");
          },
        ],
        ["focus again", () => add.focus()],
        [
          "Escape",
          async () => {
            await page.keyboard.press("Escape");
            await expect(add).toHaveValue("");
            await expect(add).toBeFocused();
          },
        ],
      ]);
      expect(await fakeHome.writes(page)).toEqual([]);
    });
  }

  test("adding keeps focus, and the new row is above the field", async ({
    page,
  }) => {
    const pane = await open(page, "home-tasks");
    const roof = page.locator("tbody", {
      has: page.getByRole("button", { name: /^Roof, / }),
    });
    const add = field(roof, "Add task");
    await add.evaluate((el) => el.scrollIntoView({ block: "center" }));
    const first = homeRow(page, TITLE);
    const top = async () => (await first.boundingBox())?.y;
    const before = await top();
    for (const title of ["Order tiles", "Seal the vents"]) {
      await add.click();
      await page.keyboard.type(title);
      await page.keyboard.press("Enter");
      await expect(toast(page, `${title}: added`)).toBeVisible();
      await expect(add).toHaveValue("");
      await expect(add).toBeFocused();
      const line = add.locator("xpath=ancestor::tr");
      await expect(
        line.locator("xpath=preceding-sibling::tr[1]"),
      ).toContainText(title);
    }
    expect(await top()).toBe(before);
    await page.keyboard.press("ControlOrMeta+z");
    await expect(toast(page, "Seal the vents: undone")).toBeVisible();
    await expect(homeRow(page, "Seal the vents")).toHaveCount(0);
    await expect(homeRow(page, "Order tiles")).toBeVisible();
    await expect(add).toBeFocused();
    await expect(pane).toBeVisible();
  });

  test("names typed straight after Enter are kept, and added in order", async ({
    page,
  }) => {
    await open(page, "home-tasks");
    const roof = page.locator("tbody", {
      has: page.getByRole("button", { name: /^Roof, / }),
    });
    const add = field(roof, "Add task");
    await fakeHome.slow(page, 300);
    await add.click();
    const names = ["Order tiles", "Buy tarps", "Rent a ladder"];
    for (const name of names) {
      await page.keyboard.type(name);
      await page.keyboard.press("Enter");
      await expect(add).toHaveValue("");
    }
    await page.keyboard.type("Half typed");
    await expect(toast(page, "Rent a ladder: added")).toBeVisible();
    const rows = roof.locator("tr[data-row-id] th");
    const shown = await rows.allTextContents();
    expect(shown.slice(-3)).toEqual(names);
    const sent = (await fakeHome.writes(page)).map((w) => w.body.title);
    expect(sent).toEqual(names);
    await expect(add).toHaveValue("Half typed");
  });

  for (const [name, scenario, label, button] of [
    ["a table's", "home-tasks", "Add task", /^Roof, /],
    ["a panel's", "panel-add", "Add decision", null],
  ] as const) {
    test(`${name} Add row stays clear of the toast, and scrolls only for that`, async ({
      page,
    }) => {
      const pane = await open(page, scenario);
      const panel = recordPanel(page);
      const add = button
        ? field(
            page.locator("tbody", {
              has: page.getByRole("button", { name: button }),
            }),
            label,
          )
        : field(panel, label);
      const line = add.locator("xpath=ancestor::*[self::tr or self::li]");
      const scroller = button ? pane : panel.locator("> div");
      const top = () => scroller.evaluate((el) => el.scrollTop);
      const adds = async (title: string) => {
        await add.click();
        await page.keyboard.type(title);
        await page.keyboard.press("Enter");
        await expect(toast(page, `${title}: added`)).toBeVisible();
        await expect(
          line.locator("xpath=preceding-sibling::*[1]"),
        ).toBeVisible();
      };
      await add.evaluate((el) => el.scrollIntoView({ block: "center" }));
      const before = await top();
      await adds("In the middle");
      expect(await top()).toBe(before);
      // The last row in view, where the next one pushes it under the toast.
      await line.evaluate((el) => el.scrollIntoView({ block: "end" }));
      const room = () =>
        line.evaluate((el) => {
          const toast = document.querySelector("[data-action=dismiss]")
            ?.parentElement as HTMLElement;
          return (
            toast.getBoundingClientRect().top -
            el.getBoundingClientRect().bottom
          );
        });
      for (const title of ["At the foot", "And again"]) {
        await adds(title);
        await expect.poll(room).toBeGreaterThanOrEqual(0);
      }
      await expect(add).toBeFocused();
    });
  }

  test("a scroll away before an Add's answer holds", async ({ page }) => {
    const pane = await open(page, "home-tasks");
    const add = field(page, "Add task").first();
    await fakeHome.slow(page, 300);
    await add.click();
    await page.keyboard.type("Order tiles");
    await page.keyboard.press("Enter");
    const away = await pane.evaluate((el) => {
      el.scrollTo({ top: 700 });
      return el.scrollTop;
    });
    await expect(add).not.toBeInViewport();
    await expect(toast(page, "Order tiles: added")).toBeVisible();
    const row = homeRow(page, "Order tiles");
    await expect(row).toBeAttached();
    // The row came above the view, which the browser keeps on what it shows.
    const height = (await row.boundingBox())?.height ?? 0;
    const top = () => pane.evaluate((el) => el.scrollTop);
    await page.evaluate(() => new Promise(requestAnimationFrame));
    expect([away, away + height]).toContain(await top());
    await expect(add).not.toBeInViewport();
    await expect(add).toBeFocused();
  });

  test("an Add row lines up: its words with the names, its Plus with their avatars, its second Add with Status", async ({
    page,
  }) => {
    const left = (at: Locator) =>
      at.evaluate((el) => {
        const range = document.createRange();
        range.selectNodeContents(el);
        const pad = Number.parseFloat(getComputedStyle(el).paddingLeft);
        return el instanceof HTMLInputElement
          ? el.getBoundingClientRect().left + pad
          : range.getBoundingClientRect().left;
      });
    const middle = async (at: Locator) => {
      const box = await at.boundingBox();
      return (box?.x ?? 0) + (box?.width ?? 0) / 2;
    };
    for (const [scenario, name, label] of [
      ["home-people", "Summit Roofing", "Add firm"],
      ["home-places", "Kitchen", "Add place"],
    ]) {
      await open(page, scenario);
      const row = homeRow(page, name);
      const add = field(page, label).first();
      const words = row.getByRole("link", { name }).first();
      const pad = await words.evaluate((el) =>
        Number.parseFloat(getComputedStyle(el).paddingLeft),
      );
      expect(await left(add)).toBeCloseTo(
        ((await words.boundingBox())?.x ?? 0) + pad,
        0,
      );
      expect(
        await middle(add.locator("xpath=preceding-sibling::span")),
      ).toBeCloseTo(
        await middle(row.locator("th [aria-hidden], th [role=img]").first()),
        0,
      );
    }
    await open(page, "projects-add-steps");
    const second = await field(page, "Add decision").first().boundingBox();
    const status = await page
      .getByRole("columnheader", { name: "Status" })
      .boundingBox();
    expect(second?.x).toBe(status?.x);
  });

  test("text left half typed keeps a quiet ring", async ({ page }) => {
    await open(page, "home-tasks");
    const add = field(page, "Add task").first();
    const ring = () => add.evaluate((el) => getComputedStyle(el).boxShadow);
    expect(await ring()).toBe("none");
    await add.fill("Half typed");
    const focused = await ring();
    await add.blur();
    expect(await ring()).toMatch(/0px 0px 0px 1px inset$/);
    expect(await ring()).not.toBe(focused);
  });

  test("a firm's panel ends its work with one quiet Add, and a refusal in its dialog moves nothing", async ({
    page,
  }) => {
    await open(page, "people-edit");
    const panel = recordPanel(page);
    const name = "Add task for Summit Roofing";
    const add = panel.getByRole("button", { name });
    await expect(add).toHaveCount(1);
    await add.click();
    const dialog = page.getByRole("dialog", { name });
    await dialog.getByLabel("Title").fill("Order tiles");
    await page.keyboard.press("Enter");
    await expect(dialog.getByLabel("Project")).toBeFocused();
    await dialog.getByLabel("Project").selectOption({ label: "Roof" });
    await fakeHome.refuse(page, "Order tiles", REFUSAL);
    const send = dialog.getByRole("button", { name: "Add", exact: true });
    const before = [await dialog.boundingBox(), await send.boundingBox()];
    await send.click();
    await expect(dialog.getByRole("alert")).toHaveText(REFUSAL);
    expect([await dialog.boundingBox(), await send.boundingBox()]).toEqual(
      before,
    );
    await expect(page.locator("[data-action=dismiss]")).toHaveCount(0);
    await dialog.getByLabel("Title").fill("Seal the vents");
    await send.click();
    await expect(dialog).toHaveCount(0);
    await expect(toast(page, "Seal the vents: added")).toBeVisible();
    await expect(
      panel.locator("section", {
        has: page.getByRole("heading", { name: "Roof" }),
      }),
    ).toContainText("Seal the vents");
  });

  test("another person's change while I type in an Add row keeps my text, my caret and the field", async ({
    page,
  }) => {
    await open(page, "tasks-add");
    const add = field(page, "Add task").first();
    await add.fill("Order the tiles");
    const node = await add.elementHandle();
    await add.evaluate((el: HTMLInputElement) => el.setSelectionRange(5, 5));
    const [task] = await page
      .locator("tr[data-row-id]")
      .evaluateAll((rows) => rows.map((r) => r.getAttribute("data-row-id")));
    await fakeHome.change(page, task ?? "", { status: "on_hold" });
    await expect(page.locator("tr[data-row-id]").first()).toContainText(
      "On hold",
    );
    await expect(add).toHaveValue("Order the tiles");
    await expect(add).toBeFocused();
    expect(
      await node?.evaluate((el) => [
        el.isConnected,
        (el as HTMLInputElement).selectionStart,
      ]),
    ).toEqual([true, 5]);
  });

  test("an Add that is refused keeps its text in its ring, and nothing moves", async ({
    page,
  }) => {
    await open(page, "home-places");
    const add = field(page, "Add place").first();
    await add.evaluate((el) => el.scrollIntoView({ block: "center" }));
    await fakeHome.refuse(page, "Porch", REFUSAL);
    await expectStill(page, add.locator(".."), [
      ["focus", () => add.focus()],
      ["type", () => page.keyboard.type("Porch")],
      [
        "refused",
        async () => {
          await page.keyboard.press("Enter");
          await expect(toast(page, `Porch: ${REFUSAL}`)).toBeVisible();
          await expect(add).toHaveValue("Porch");
          await expect(add).toHaveAttribute("aria-invalid", "true");
        },
      ],
    ]);
  });

  /** A field's words as drawn, its ring, its caret and its row's fill left out. */
  const wordsShot = (box: Locator) =>
    box.screenshot({
      animations: "disabled",
      caret: "hide",
      style:
        "*{box-shadow:none!important}tr>*{background:none!important;transition:none!important}",
    });
  for (const [name, scenario, label] of [
    ["a title", "home-tasks-panel", `Rename: ${TITLE}`],
    ["a field", "home-tasks-panel", `Change Lead time (days): ${TITLE}`],
    ["a page's title", "record-page-project", "Rename: Roof"],
    ["a cell's text", "home-people", "Change Trade: Summit Roofing"],
  ] as const) {
    test(`the words of ${name} do not move a pixel when it takes focus`, async ({
      page,
    }) => {
      await open(page, scenario);
      const input = field(page, label);
      const box = input.locator("..");
      const before = await wordsShot(box);
      await input.focus();
      expect((await wordsShot(box)).equals(before)).toBe(true);
    });
  }

  test("a click in a word puts the caret there, in a title and in notes", async ({
    page,
  }) => {
    await open(page, "home-tasks-panel");
    const panel = recordPanel(page);
    /** The middle of the gap before `word` in `el`'s text, on the page. */
    const placeOf = (el: Locator, word: string) =>
      el.evaluate((el, word) => {
        const text = [...el.childNodes].find((n) => n.nodeType === 3) as Text;
        const range = document.createRange();
        const at = text.data.indexOf(word);
        range.setStart(text, at);
        range.setEnd(text, at + 1);
        const { left, top, height } = range.getBoundingClientRect();
        return { x: left + 1, y: top + height / 2 };
      }, word);
    const caret = (input: Locator) =>
      input.evaluate((el: HTMLTextAreaElement) => [
        el.selectionStart,
        el.selectionEnd,
      ]);
    const title = await placeOf(
      panel.getByRole("heading", { level: 2 }),
      "date",
    );
    await page.mouse.click(title.x, title.y);
    const name = field(panel, `Rename: ${TITLE}`);
    await expect(name).toBeFocused();
    expect(await caret(name)).toEqual([
      TITLE.indexOf("date"),
      TITLE.indexOf("date"),
    ]);

    const notes = field(panel, `Change Notes: ${TITLE}`);
    const stored = await notes.inputValue();
    const word = await placeOf(
      panel.locator("p", { hasText: "Bob sent" }),
      "Dec 2",
    );
    await page.mouse.click(word.x, word.y);
    await expect(notes).toBeFocused();
    const at = stored.indexOf("Dec 2");
    expect(await caret(notes)).toEqual([at, at]);
  });

  test("another person's change while I type keeps my text, my caret and the field", async ({
    page,
  }) => {
    await open(page, "home-tasks-panel");
    const input = field(page, `Rename: ${TITLE}`);
    const node = await input.elementHandle();
    await input.focus();
    await input.evaluate((el: HTMLTextAreaElement) =>
      el.setSelectionRange(el.value.length, el.value.length),
    );
    await page.keyboard.type(" soon");
    await page.keyboard.press("ArrowLeft");
    const at = TITLE.length + 4;
    await fakeHome.change(page, "00000000-0000-4000-8000-000000000002", {
      title: "Book the crew",
      status: "on_hold",
    });
    await expect(homeRow(page, "Book the crew")).toBeVisible();
    expect(
      await page.evaluate((el) => {
        const field = document.activeElement as HTMLTextAreaElement;
        return [field === el, field.value, field.selectionStart];
      }, node),
    ).toEqual([true, `${TITLE} soon`, at]);
    // The last write wins, and says what I saw.
    await page.keyboard.press("Enter");
    await expect(toast(page, `${TITLE} soon: renamed`)).toBeVisible();
    expect((await fakeHome.writes(page))[0].body).toMatchObject({
      changes: { title: `${TITLE} soon` },
      expect: { title: TITLE },
    });
    await page.getByRole("button", { name: "Undo" }).click();
    await expect(homeRow(page, "Book the crew")).toBeVisible();
  });

  test("two quick edits: Undo takes back the second, and does nothing while it is on its way", async ({
    page,
  }) => {
    await open(page, "home-tasks");
    const row = homeRow(page, GUTTERS);
    await editor(row, "Who", GUTTERS).click();
    await find(page, "oak", "Oak Fence Co")();
    await expect(toast(page, `${GUTTERS}: Oak Fence Co`)).toBeVisible();
    await fakeHome.slow(page, 500);
    await editor(row, "Status", GUTTERS).click();
    await item(page, "On hold")();
    await expect(toast(page, `${GUTTERS}: Oak Fence Co`)).toHaveCount(0);
    await page.keyboard.press("ControlOrMeta+z");
    await expect(toast(page, `${GUTTERS}: On hold`)).toBeVisible();
    expect(await fakeHome.writes(page)).toHaveLength(2);
    await page.keyboard.press("ControlOrMeta+z");
    await expect(toast(page, `${GUTTERS}: undone`)).toBeVisible();
    await expect(row).toContainText("Ready");
    await expect(row).toContainText("Oak Fence Co");
  });

  test("an editor on the last row in view is whole", async ({ page }) => {
    const pane = await open(page, "home-tasks");
    const shown = await pane.boundingBox();
    const rows = page.locator("tr[data-row-id]").filter({ visible: true });
    const boxes = await rows.evaluateAll((els) =>
      els.map((el) => el.getBoundingClientRect().bottom),
    );
    const bottom = (shown?.y ?? 0) + (shown?.height ?? 0);
    const last = boxes.filter((b) => b <= bottom).length - 1;
    for (const label of ["Status", "Who", "Due"]) {
      await rows
        .nth(last)
        .getByRole("button", { name: new RegExp(`^Change ${label}: `) })
        .click();
      await expect(layer(page)).toBeInViewport({ ratio: 1 });
      await page.keyboard.press("Escape");
    }
  });

  test("Tab to a cell under the sticky header shows it", async ({ page }) => {
    const pane = await open(page, "home-tasks");
    const row = homeRow(page, GUTTERS);
    await pane.evaluate(
      (el, top) => {
        el.scrollTop += top - el.getBoundingClientRect().top;
      },
      (await row.boundingBox())?.y ?? 0,
    );
    await editor(row, "Who", GUTTERS).evaluate((el) =>
      (el as HTMLElement).focus({ preventScroll: true }),
    );
    await page.keyboard.press("Shift+Tab");
    const status = editor(row, "Status", GUTTERS);
    await expect(status).toBeFocused();
    const at = await status.boundingBox();
    const uncovered = await page.evaluate(
      ({ x, y }) =>
        document.elementFromPoint(x, y)?.closest("button")?.ariaLabel,
      { x: (at?.x ?? 0) + 4, y: (at?.y ?? 0) + 4 },
    );
    expect(uncovered).toBe(`Change Status: ${GUTTERS}`);
  });

  test("keyboard only: Tab to a status, change it, Tab to a date, change it, undo", async ({
    page,
  }) => {
    await open(page, "home-tasks");
    const row = homeRow(page, GUTTERS);
    await row.getByRole("link").focus();
    await page.keyboard.press("Tab");
    await expect(editor(row, "Status", GUTTERS)).toBeFocused();
    await page.keyboard.press("ArrowDown");
    await expect(
      layer(page).getByRole("menuitemradio", { name: "Ready" }),
    ).toBeFocused();
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("Enter");
    await expect(toast(page, `${GUTTERS}: On hold`)).toBeVisible();
    await page.keyboard.press("Tab");
    await page.keyboard.press("Tab");
    await expect(editor(row, "Due", GUTTERS)).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(field(layer(page), "Due")).toBeFocused();
    await page.keyboard.type("12/21");
    await page.keyboard.press("Enter");
    await expect(field(layer(page), "Why (needed)")).toBeFocused();
    await page.keyboard.type("The crew asked");
    await page.keyboard.press("Enter");
    await expect(toast(page, `${GUTTERS}: Dec 21`)).toBeVisible();
    await expect(editor(row, "Due", GUTTERS)).toBeFocused();
    await page.keyboard.press("ControlOrMeta+z");
    await expect(toast(page, `${GUTTERS}: undone`)).toBeVisible();
    await expect(row).toContainText("Dec 19");
    await expect(row).toContainText("On hold");
  });

  test("a step's project is edited on its row", async ({ page }) => {
    // It shows in a list that does not group by it.
    await openScenario(page, "home-needs-you");
    const row = homeRow(page, TITLE);
    const cell = row
      .locator("td")
      .filter({ has: editor(page, "Project", TITLE) });
    await expectStill(page, cell, [
      ["open", () => cell.getByRole("button").click()],
      [
        "pick",
        async () => {
          await find(page, "kit", "Kitchen")();
          await expect(toast(page, `${TITLE}: Kitchen`)).toBeVisible();
        },
      ],
    ]);
  });
});
