/**
 * Every scenario of the dev-only fixture route, light and dark, on the laptop, wide and
 * phone projects: Satoshi must load, the page must not scroll sideways, and axe must find
 * nothing serious or critical. Scenarios with baselines for the project must match them.
 *
 * Needs only Vite (no API, no database): `BROWSER=none pnpm dev`, or another port with
 * E2E_BASE_URL. One scenario: `pnpm shot <scenario> [project]`. All of them:
 *   pnpm exec playwright test e2e/home-table.fixture.spec.ts --project=laptop --project=wide --project=phone
 * Set E2E_SHOTS to a folder to save review shots. Update baselines only on purpose, with
 * `--update-snapshots`, after reading the new shots.
 */
import { join } from "node:path";
import { expect, type Page, test } from "@playwright/test";
import { type BaselineProject, SCENARIOS } from "../src/dev/home-scenarios";
import {
  blockingViolations,
  expectInPlace,
  expectNoSideScroll,
  expectSatoshi,
} from "./helpers";

const SHOTS = process.env.E2E_SHOTS;
/** The browser's clock, so dates the web words do not move between runs. */
const NOW = "2026-12-17T10:00:00Z";

for (const [name, scenario] of Object.entries(SCENARIOS)) {
  for (const scheme of ["light", "dark"] as const) {
    test(`${name} ${scheme}`, async ({ page }, info) => {
      await page.clock.setFixedTime(NOW);
      await page.emulateMedia({ colorScheme: scheme });
      await page.goto(`/dev/home?scenario=${name}&theme=${scheme}`);
      await page.locator(`[data-scenario-ready="${name}"]`).waitFor();
      // A scenario with steps after its first paint marks itself pending until they land.
      await page
        .locator("[data-scenario-pending]")
        .waitFor({ state: "detached" });
      await expect(page.locator("[data-scenario-error]")).toHaveCount(0);
      await expectSatoshi(page);

      const hover = page.locator("[data-shot-hover], [data-shot-press]");
      if (await hover.count()) await hover.first().hover();
      if (await page.locator("[data-shot-press]").count()) {
        await page.mouse.down();
      }
      // Focus from script, before any click, draws the keyboard's focus ring.
      await page.evaluate(() => {
        const marked = document.querySelector("[data-shot-focus]");
        const target = marked?.matches("a, button, input")
          ? marked
          : marked?.querySelector("input:checked, button, a");
        (target as HTMLElement | null | undefined)?.focus();
      });

      await expectNoSideScroll(page);
      expect(await blockingViolations(page), "accessibility").toEqual([]);

      if (SHOTS) {
        await page.screenshot({
          path: join(SHOTS, `${name}-${info.project.name}-${scheme}.png`),
          fullPage: true,
          animations: "disabled",
          caret: "hide",
        });
      }
      if (scenario.baselines.includes(info.project.name as BaselineProject)) {
        await expect(page).toHaveScreenshot(`${name}-${scheme}.png`, {
          fullPage: false,
          animations: "disabled",
          caret: "hide",
          // Rendering on this machine is deterministic, so any real change fails.
          maxDiffPixels: 25,
        });
      }
    });
  }
}

/** The Tasks columns the read hides, which show only past the title's cap. */
const HIDDEN_BY_DEFAULT = ["Owner", "Firm due", "Changed"];

/** Opens a scenario in the light scheme and waits for its table. */
async function open(page: Page, name: string) {
  await page.clock.setFixedTime(NOW);
  await page.goto(`/dev/home?scenario=${name}&theme=light`);
  await page.locator(`[data-scenario-ready="${name}"]`).waitFor();
  await page.locator("[data-scenario-pending]").waitFor({ state: "detached" });
  await page.locator("table").waitFor();
  return page.locator("[data-home-pane]");
}

/** A box's place and size on screen. */
const box = async (page: Page, selector: string) =>
  page
    .locator(selector)
    .first()
    .evaluate((el) => {
      const r = el.getBoundingClientRect();
      return { top: r.top, left: r.left, width: r.width, height: r.height };
    });

test.describe("the table", () => {
  test("table: its sizes and first screen match the spec", async ({
    page,
  }, info) => {
    test.skip(
      info.project.name === "phone",
      "spec 10 gives these sizes for the laptop and wide panes only",
    );
    const pane = await open(page, "tasks-300");
    const content = await pane.evaluate((el) => el.clientWidth - 48);
    expect(content).toBe(info.project.name === "wide" ? 1608 : 1128);
    expect((await box(page, "thead th")).height).toBe(32);
    expect((await box(page, "tr[data-row-id]")).height).toBe(36);
    expect((await box(page, "th[scope=rowgroup]")).height).toBe(52);
    const lead = await box(page, "tr[data-row-id] td");
    const mark = await box(page, "tr[data-row-id] td button");
    expect(lead.width).toBe(36);
    expect([mark.left - lead.left, mark.left - lead.left + mark.width]).toEqual(
      [6, 30],
    );
    // No link in a cell but the title's.
    expect(await page.locator("td a").count()).toBe(0);
    // Rows wholly in the first screen; the groups' headers and Add rows take the rest.
    const shown = await pane.evaluate((el) => {
      const p = el.getBoundingClientRect();
      return [...el.querySelectorAll("tr[data-row-id]")].filter((r) => {
        const b = r.getBoundingClientRect();
        return b.top >= p.top && b.bottom <= p.bottom;
      }).length;
    });
    // Ten-row groups: each group's header and Add row take their room.
    expect(shown).toBe(info.project.name === "wide" ? 20 : 17);
  });

  test("table: the header sticks, and a group's header sticks under it", async ({
    page,
  }) => {
    const pane = await open(page, "tasks-300");
    const paneBox = await pane.boundingBox();
    const paneTop = paneBox?.y ?? 0;
    // A point on the group header's band, inside the pane at every width.
    const x = (paneBox?.x ?? 0) + 100;
    // Group 3's first row just under the stuck headers: group 3's header is the one stuck.
    const third = await pane.evaluate((el) => {
      const body = el.querySelectorAll("tbody")[2];
      const row = body.querySelector("tr[data-row-id]") as HTMLElement;
      el.scrollTop +=
        row.getBoundingClientRect().top -
        el.getBoundingClientRect().top -
        32 -
        52 -
        10;
      return body.querySelector("th[scope=rowgroup]")?.textContent;
    });
    expect((await box(page, "thead th")).top).toBe(paneTop);
    const stuck = await page.evaluate(
      ({ x, y }) =>
        document.elementFromPoint(x, y + 32 + 26)?.closest("th[scope=rowgroup]")
          ?.textContent,
      { x, y: paneTop },
    );
    expect(stuck).toBe(third);
  });

  test("table: the next page loads as the foot nears, and Load more focuses its first row", async ({
    page,
  }) => {
    const pane = await open(page, "tasks-300");
    const rows = page.locator("tr[data-row-id]");
    await expect(rows).toHaveCount(100);
    await pane.evaluate((el) => el.scrollTo({ top: el.scrollHeight }));
    await expect(rows).toHaveCount(200);
    await page
      .getByRole("button", { name: "Load more" })
      .evaluate((b) => (b as HTMLElement).click());
    await expect(rows).toHaveCount(300);
    await expect(
      page.locator("tr[data-row-id]").nth(200).locator("th a"),
    ).toBeFocused();
  });

  test("table: Sort again sits under the column header, below the sorted line", async ({
    page,
  }) => {
    const pane = await open(page, "tasks-sorted-order-changed");
    const pill = page.getByRole("button", { name: "Sort again" });
    const head = async () => (await box(page, "thead th")).top + 32;
    expect((await pill.boundingBox())?.y).toBe((await head()) + 8);
    // Scrolled, the header sticks at the pane's top and the pill follows it.
    await pane.evaluate((el) => el.scrollTo({ top: 400 }));
    await expect
      .poll(async () => (await pill.boundingBox())?.y)
      .toBe((await head()) + 8);
  });

  test("table: Comfortable rows are 44 and the Add row 36", async ({
    page,
  }) => {
    await open(page, "tasks-comfortable");
    expect((await box(page, "tr[data-row-id]")).height).toBe(44);
    const add = page
      .locator("tbody tr")
      .filter({ hasText: /^Add task$/ })
      .first();
    expect((await add.boundingBox())?.height).toBe(36);
  });

  test("table: the open row is filled and barred", async ({ page }) => {
    await open(page, "tasks-open-row");
    const row = page.locator('tr[aria-current="true"]');
    await expect(row).toHaveCount(1);
    const look = await row.evaluate((tr) => {
      const probe = document.createElement("div");
      probe.style.background = "var(--accent)";
      probe.style.boxShadow = "inset 2px 0 0 var(--primary)";
      document.body.append(probe);
      const want = getComputedStyle(probe);
      const cells = [...tr.children].map(
        (c) => getComputedStyle(c).backgroundColor,
      );
      const result = {
        filled: cells.every((c) => c === want.backgroundColor),
        bar: getComputedStyle(tr.children[0]).boxShadow.includes(
          want.boxShadow,
        ),
      };
      probe.remove();
      return result;
    });
    expect(look).toEqual({ filled: true, bar: true });
  });

  test("table: a 40 px drag widens a column by 40, and the title gives the room it has", async ({
    page,
  }) => {
    const pane = await open(page, "tasks-300");
    /** The shown columns' widths by header, and the room the pane gives them. */
    const layout = async () => {
      const labels = await page
        .locator("thead th")
        .evaluateAll((ths) => ths.map((th) => th.textContent ?? ""));
      const widths = await page
        .locator("col")
        .evaluateAll((cols) =>
          cols.map((c) => c.getBoundingClientRect().width),
        );
      const room = await pane.evaluate((el) => el.clientWidth - 48);
      return {
        room,
        labels,
        width: (label: string) => widths[labels.indexOf(label)],
        others: widths.reduce(
          (sum, w, i) => (labels[i] === "Task" ? sum : sum + w),
          0,
        ),
      };
    };
    const before = await layout();
    // Due never drops, so its handle is there at every width.
    const handle = page.getByRole("separator", { name: "Resize Due" });
    await handle.scrollIntoViewIfNeeded();
    const at = await handle.boundingBox();
    if (!at) throw new Error("no handle");
    await page.mouse.move(at.x + at.width / 2, at.y + at.height / 2);
    await page.mouse.down();
    await page.mouse.move(at.x + at.width / 2 + 40, at.y + at.height / 2, {
      steps: 4,
    });
    await page.mouse.up();
    const after = await layout();

    expect(after.width("Due")).toBe(before.width("Due") + 40);
    // The title takes what the others leave, never under its least 240.
    expect(after.width("Task")).toBe(Math.max(240, after.room - after.others));
    // The room may hide a column shown only past the title's cap; no other goes.
    const gone = before.labels.filter((l) => !after.labels.includes(l));
    expect(gone.filter((l) => !HIDDEN_BY_DEFAULT.includes(l))).toEqual([]);
    if (gone.length === 0) {
      expect(after.width("Task")).toBe(
        Math.max(240, before.width("Task") - 40),
      );
    }
  });
});

test.describe("the table at every width", () => {
  test("table: a header click re-reads the fixture sorted, under the sorted line", async ({
    page,
  }) => {
    await open(page, "tasks-open-row");
    const roof = () =>
      page
        .locator("tbody")
        .first()
        .locator("th[scope=row]")
        .evaluateAll((ths) => ths.map((th) => th.textContent));
    await page.getByRole("button", { name: "Due", exact: true }).click();
    await expect(page.getByText("Sorted by Due ·")).toBeVisible();
    await expect
      .poll(roof)
      .toEqual([
        "Book a start date",
        "Clear the gutters before the crew arrives",
        "Photograph the attic before work starts",
        "Move the car out of the driveway",
        "Tear off and replace",
        "Get three roof quotes",
        "Insulate the attic while the roof is open",
      ]);
    await page.getByRole("button", { name: "Back to order" }).click();
    await expect(page.getByText("Sorted by Due ·")).toHaveCount(0);
    await expect
      .poll(async () => (await roof())[1])
      .toBe("Tear off and replace");
  });

  test("table: Done shows in place, deep in the list: the row leaves, its neighbours hold still, the toast says so", async ({
    page,
  }) => {
    const pane = await open(page, "tasks-300");
    const rows = page.locator("tr[data-row-id]");
    const byId = async (n: number) =>
      page.locator(
        `tr[data-row-id="${await rows.nth(n).getAttribute("data-row-id")}"]`,
      );
    const row = await byId(60);
    const above = await byId(59);
    await row.evaluate((el) => el.scrollIntoView({ block: "center" }));
    const title = await row.locator("th[scope=row]").textContent();
    const circle = row.getByRole("button", { name: /^Mark done: / });
    await circle.focus();
    await expectInPlace(
      page,
      { scroller: pane, row: above, focus: "left", name: "Done" },
      {
        act: () => circle.press("Space"),
        done: async () => {
          await expect(row).toHaveCount(0);
          await expect(
            page.getByRole("status").filter({ hasText: `${title}: done` }),
          ).toBeVisible();
        },
      },
    );
  });

  test("table: every cut title carries its full words", async ({
    page,
  }, info) => {
    await open(page, "tasks-long-titles");
    const titles = await page
      .locator("th[scope=row] a")
      .evaluateAll((links) =>
        links
          .filter((a) => a.scrollWidth > a.clientWidth)
          .map((a) => [a.textContent, a.getAttribute("title")]),
      );
    expect(titles.length, info.project.name).toBeGreaterThan(0);
    for (const [text, title] of titles) expect(title).toBe(text);
  });
});
