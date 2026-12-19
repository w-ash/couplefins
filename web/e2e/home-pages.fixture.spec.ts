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
import { expectInPlace } from "./helpers";

/** The browser's clock, so dates the web words do not move between runs. */
const NOW = "2026-12-17T10:00:00Z";

/** Opens a scenario of the real shell in the light scheme and waits for what it shows. */
async function open(page: Page, name: string) {
  await page.clock.setFixedTime(NOW);
  await page.goto(`/dev/home?scenario=${name}&theme=light`);
  await page.locator(`[data-scenario-ready="${name}"]`).waitFor();
  await page.locator("[data-scenario-pending]").waitFor({ state: "detached" });
  return page.locator("[data-home-pane]");
}

const panel = (page: Page) =>
  page.getByRole("complementary", { name: "Details" });

/** A row of the table by its title. */
const row = (page: Page, title: string) =>
  page.locator("tr[data-row-id]").filter({
    has: page.locator("th[scope=row]", { hasText: title }),
  });

/** Opens a row's record in the panel by a click on its row, away from its controls. */
async function openRow(page: Page, title: string) {
  await row(page, title).locator("td").nth(2).click();
  await expect(panel(page).getByRole("heading", { level: 2 })).toHaveText(
    title,
  );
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
    const target = row(page, title);
    const above = row(page, "Get the insurer's list of fixes");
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
          await expect(
            page.getByRole("status").filter({ hasText: `${title}: done` }),
          ).toBeVisible();
        },
      },
    );
    expect(await paneNode?.evaluate((el) => el.isConnected)).toBe(true);
  });

  test("pages: a header click under an open panel sorts the list, and the panel stays", async ({
    page,
  }) => {
    await open(page, "home-tasks-panel");
    const heading = panel(page).getByRole("heading", { level: 2 });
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
    await expect(panel(page)).toBeVisible();
    expect(await top()).toBe(before);
    await panel(page).getByRole("button", { name: "Close details" }).click();
    await expect(panel(page)).toHaveCount(0);
    expect(await top()).toBe(before);
  });

  test("pages: the sidebar folds to a rail beside a panel under 1600 px, and the pane has the room the spec gives", async ({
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
