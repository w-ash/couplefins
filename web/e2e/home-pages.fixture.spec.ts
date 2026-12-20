/**
 * The real Home pages in the real shell, on the dev fixture route over its fake API: a
 * change shows where the reader is, the list under an open panel keeps its params, a
 * drag moves a row, and the shell's widths. Each scenario's look, axe and baselines are checked by
 * `home-table.fixture.spec.ts`, which runs every scenario.
 *
 * Needs only Vite: `BROWSER=none pnpm dev`, or another port with E2E_BASE_URL.
 *   pnpm exec playwright test e2e/home-pages.fixture.spec.ts --project=laptop --project=wide --project=phone
 */
import { join } from "node:path";
import { expect, type Page, test } from "@playwright/test";
import {
  blockingViolations,
  expectInPlace,
  homeRow,
  moveOver,
  openRow,
  openScenario,
  recordPanel,
  rowTitles,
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
    await shown.locator("td").nth(2).click();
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

    const scroller = panel.locator(".overflow-y-auto");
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
      scroll: 0,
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
