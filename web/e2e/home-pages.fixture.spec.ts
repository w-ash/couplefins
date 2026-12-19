/**
 * The real Home pages in the real shell, on the dev fixture route over its fake API: a
 * change shows where the reader is, the list under an open panel keeps its params, and
 * the shell's widths. Each scenario's look, axe and baselines are checked by
 * `home-table.fixture.spec.ts`, which runs every scenario.
 *
 * Needs only Vite: `BROWSER=none pnpm dev`, or another port with E2E_BASE_URL.
 *   pnpm exec playwright test e2e/home-pages.fixture.spec.ts --project=laptop --project=wide --project=phone
 */
import { expect, type Page, test } from "@playwright/test";
import {
  expectInPlace,
  homeRow,
  openRow,
  openScenario,
  recordPanel,
  toast,
} from "./helpers";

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
    const title = "Replace the smoke detectors";
    const target = homeRow(page, title);
    const above = homeRow(page, "Get the insurer's list of fixes");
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
      .toBe("Clear the gutters before the crew arrives");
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
