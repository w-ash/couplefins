/**
 * Home on the phone, on the dev fixture route over its fake API: the tabs and their
 * badge, the More sheet, the list of rows, Done from a row, a row opening its record
 * full screen, Back to the list's place, the record's order, and Needs you's "Also".
 * At a laptop's widths the same scenarios draw the laptop's pages. Each scenario's look,
 * axe and baselines are checked by `home-table.fixture.spec.ts`, which runs every one.
 *
 * Needs only Vite: `BROWSER=none pnpm dev`, or another port with E2E_BASE_URL.
 *   pnpm exec playwright test e2e/home-phone.fixture.spec.ts --project=laptop --project=wide --project=phone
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
  return page.locator("main");
}

const tabs = (page: Page) =>
  page.getByRole("navigation", { name: "Mobile navigation" });

/** A list's row by its title. */
const row = (page: Page, title: string) =>
  page.locator("li[data-row-id]").filter({ hasText: title });

/** Every box's height under `selector`, rounded. */
const heights = (page: Page, selector: string) =>
  page
    .locator(selector)
    .evaluateAll((els) =>
      els.map((el) => Math.round(el.getBoundingClientRect().height)),
    );

test.describe("the phone", () => {
  test.skip(({ isMobile }) => !isMobile, "the phone's layout only");

  test("phone: the tabs, and only Needs you carries a figure", async ({
    page,
  }) => {
    await open(page, "phone-tasks");
    const links = tabs(page).getByRole("link");
    await expect(links).toHaveText([
      "Projects",
      "Needs you",
      "Tasks",
      "Decisions",
    ]);
    await expect(tabs(page).getByRole("button")).toHaveText("More");
    await expect(
      tabs(page).getByRole("link", { name: "Needs you, 7", exact: true }),
    ).toBeVisible();
    await expect(tabs(page).locator("[data-count]")).toHaveCount(1);
    expect(
      await tabs(page)
        .locator("[data-count]")
        .evaluate((el) => getComputedStyle(el, "::after").content),
    ).toBe('"7"');
  });

  test("phone: More lists the other pages, each a 44 px row", async ({
    page,
  }) => {
    await open(page, "phone-shell-more");
    const sheet = page.getByRole("dialog", { name: "More pages" });
    const links = sheet.getByRole("link");
    await expect(links).toHaveText([
      "People and firms",
      "Places",
      "Captures",
      "Agent changes",
      "Settings",
      "Ask",
      /Alice$/,
    ]);
    // The pages; the signed-in person follows them.
    for (const height of await links.evaluateAll((els) =>
      els.slice(0, 6).map((el) => el.getBoundingClientRect().height),
    )) {
      expect(height).toBeGreaterThanOrEqual(44);
    }
    await expect(sheet.getByText(/\d/)).toHaveCount(0);
  });

  test("phone: a list is rows of 56 px with no table and no status pill, and <main> scrolls it", async ({
    page,
  }) => {
    const main = await open(page, "phone-tasks");
    await expect(page.locator("table")).toHaveCount(0);
    for (const height of await heights(page, "li[data-row-id]")) {
      expect(height).toBeGreaterThanOrEqual(56);
    }
    // The status is the meta line's first words, never a badge.
    const first = row(page, "Book a start date");
    await expect(first).toContainText("Late · Summit Roofing · Dec 9");
    await expect(
      first.locator(".rounded-full", { hasText: "Late" }),
    ).toHaveCount(0);
    expect(await main.evaluate((el) => el.scrollHeight > el.clientHeight)).toBe(
      true,
    );
    // Nothing in <main> reaches past it, so the page around it cannot scroll.
    expect(
      await page.evaluate(() => {
        const root = document.querySelector(".h-screen") as HTMLElement;
        return root.scrollHeight - root.clientHeight;
      }),
    ).toBe(0);
    expect(await page.locator("[data-home-pane]").count()).toBe(0);
  });

  test("phone: a row's circle is a 44 px target, and Done shows in place deep in the list", async ({
    page,
  }) => {
    const main = await open(page, "phone-tasks");
    const title = "Replace the smoke detectors";
    const target = row(page, title);
    await target.evaluate((el) => el.scrollIntoView({ block: "center" }));
    expect(await main.evaluate((el) => el.scrollTop)).toBeGreaterThan(400);
    const circle = target.getByRole("button", { name: `Mark done: ${title}` });
    const box = await circle.boundingBox();
    expect(box?.width).toBe(44);
    expect(box?.height).toBe(44);
    const aboveTitle = await target.evaluate(
      (el) =>
        el.previousElementSibling?.querySelector(".line-clamp-2")?.textContent,
    );
    const above = row(page, aboveTitle ?? "");
    await expectInPlace(
      page,
      { scroller: main, row: above, focus: "left", name: "Done" },
      {
        act: () => circle.tap(),
        done: async () => {
          await expect(target).toHaveCount(0);
          await expect(
            page.getByRole("status").filter({ hasText: `${title}: done` }),
          ).toBeVisible();
        },
      },
    );
    // The toast sits above the tabs.
    const toast = await page
      .getByRole("status")
      .filter({ hasText: `${title}: done` })
      .boundingBox();
    const bar = await tabs(page).boundingBox();
    expect((toast?.y ?? 0) + (toast?.height ?? 0)).toBeLessThanOrEqual(
      bar?.y ?? 0,
    );
  });

  test("phone: a long title wraps to two lines and is cut", async ({
    page,
  }) => {
    await open(page, "phone-needs-you");
    const words = row(page, "Ask the city whether").locator(".line-clamp-2");
    const lines = await words.evaluate((el) => ({
      clamp: getComputedStyle(el).webkitLineClamp,
      cut: el.scrollHeight > el.clientHeight,
      lines: Math.round(
        el.clientHeight / Number.parseFloat(getComputedStyle(el).lineHeight),
      ),
    }));
    expect(lines).toEqual({ clamp: "2", cut: true, lines: 2 });
  });

  test("phone: a row opens its record full screen, and Back returns to the list's place", async ({
    page,
  }) => {
    const main = await open(page, "phone-tasks");
    const title = "Move the car out of the driveway";
    await row(page, title).evaluate((el) =>
      el.scrollIntoView({ block: "center" }),
    );
    const top = await main.evaluate((el) => el.scrollTop);
    expect(top).toBeGreaterThan(100);
    await row(page, title).getByRole("link").tap();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
    await expect(
      page.getByRole("complementary", { name: "Details" }),
    ).toHaveCount(0);
    expect(await main.evaluate((el) => el.scrollTop)).toBe(0);
    await expect(page.getByRole("heading", { level: 1 })).toBeFocused();

    await page.getByRole("button", { name: "Back to Tasks" }).tap();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Tasks");
    await expect(row(page, title)).toBeVisible();
    expect(await main.evaluate((el) => el.scrollTop)).toBe(top);
  });

  test("phone: a late task's record, in order, with More holding the rest", async ({
    page,
  }) => {
    await open(page, "phone-record");
    const main = page.locator("main");
    await expect(
      main.getByRole("navigation", { name: "Breadcrumb" }),
    ).toHaveCount(0);
    await expect(
      main.getByRole("button", { name: /^Mark done: / }),
    ).toHaveCount(0);
    // Each part's first words, in the order they show.
    const order = await main.evaluate((el) => {
      const parts = [
        "h1",
        "Late",
        "Mark done",
        "Chased today",
        "Who",
        "Due",
        "Waits on",
        "Project",
        "Comes after",
        "Show details",
        "More",
      ];
      const tops = parts.map((words) => {
        const found = [...el.querySelectorAll("h1, button, span, dt, h3")].find(
          (n) =>
            words === "h1"
              ? n.tagName === "H1"
              : n.textContent?.trim() === words,
        );
        return found ? found.getBoundingClientRect().top : null;
      });
      return tops;
    });
    expect(order.every((t) => t !== null)).toBe(true);
    expect([...order].sort((a, b) => (a ?? 0) - (b ?? 0))).toEqual(order);
    await expect(main.getByRole("button", { name: "Mark done" })).toHaveCSS(
      "height",
      "48px",
    );

    await main.getByRole("button", { name: /^More: / }).tap();
    const menu = page.getByRole("menu", { name: "More: Book a start date" });
    await expect(menu.getByRole("menuitem")).toHaveText([
      "Change",
      "Dates",
      "Comes after and places",
    ]);
    await expect(page.getByText("More: Book a start date")).toHaveCount(0);
  });

  test("phone: Show details shows the rest in place", async ({ page }) => {
    await open(page, "phone-record-details-open");
    await expect(
      page.getByRole("button", { name: "Hide details" }),
    ).toHaveAttribute("aria-expanded", "true");
    await expect(page.getByText("History 4")).toBeVisible();
    await expect(page.getByText("They asked for photos")).toBeVisible();
  });

  test("phone: Needs you lists To do and To decide, then Also with a row per section", async ({
    page,
  }) => {
    await open(page, "phone-needs-you");
    await expect(page.locator("main ul[aria-label]")).toHaveCount(2);
    await expect(page.getByRole("list", { name: "To do" })).toBeVisible();
    await expect(page.getByRole("list", { name: "To decide" })).toBeAttached();
    const also = page.getByRole("heading", { name: "Also" });
    await expect(also).toBeAttached();
    const rows = page.getByRole("link", {
      name: /^(Captures to file|Agent changes) \d+$/,
    });
    await expect(rows).toHaveCount(2);
    await expect(rows.first()).toHaveAttribute("href", /\/home\/captures/);
    await expect(rows.last()).toHaveAttribute("href", /\/home\/review/);
  });

  test("phone: an empty list shows its words and Add under the head", async ({
    page,
  }) => {
    await open(page, "phone-tasks-empty");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Tasks");
    await expect(page.getByRole("heading", { level: 2 })).toHaveText(
      "No open tasks",
    );
    await expect(page.getByRole("button", { name: "Add task" })).toBeVisible();
  });
});

test.describe("the phone's scenarios at a laptop's width", () => {
  test.skip(({ isMobile }) => !!isMobile, "the laptop's layout only");

  for (const name of ["phone-tasks", "phone-projects", "phone-needs-you"]) {
    test(`${name}: the table and its toolbar, with no phone list`, async ({
      page,
    }) => {
      await open(page, name);
      await expect(page.locator("table")).toBeVisible();
      await expect(
        page.getByRole("textbox", { name: /^Search / }),
      ).toBeVisible();
      await expect(page.locator("li[data-row-id]")).toHaveCount(0);
      await expect(page.getByRole("heading", { name: "Also" })).toHaveCount(0);
    });
  }

  test("phone-record: the record's page with its crumb, and no Back row", async ({
    page,
  }) => {
    await open(page, "phone-record");
    await expect(
      page.getByRole("navigation", { name: "Breadcrumb" }),
    ).toBeVisible();
    await expect(page.getByRole("button", { name: /^Back to / })).toHaveCount(
      0,
    );
    await expect(
      page.getByRole("button", { name: "Mark done: Book a start date" }),
    ).toBeVisible();
  });
});
