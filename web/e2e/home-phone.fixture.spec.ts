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
import { expect, type Locator, type Page, test } from "@playwright/test";
import {
  expectInPlace,
  expectStill,
  fakeHome,
  openScenario,
  phoneRow,
  recordPanel,
  type Step,
  toast,
} from "./helpers";

/** Opens a scenario of the real shell and returns its scroller, `<main>`. */
async function open(page: Page, name: string) {
  await openScenario(page, name);
  return page.locator("main");
}

const tabs = (page: Page) =>
  page.getByRole("navigation", { name: "Mobile navigation" });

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
      "Inbox",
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
    const first = phoneRow(page, "Book a start date");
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
    const title = "Order cabinet handles";
    const target = phoneRow(page, title);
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
    const above = phoneRow(page, aboveTitle ?? "");
    await expectInPlace(
      page,
      { scroller: main, row: above, focus: "left", name: "Done" },
      {
        act: () => circle.tap(),
        done: async () => {
          await expect(target).toHaveCount(0);
          await expect(toast(page, `${title}: done`)).toBeVisible();
        },
      },
    );
    // The toast sits above the tabs.
    const shown = await toast(page, `${title}: done`).boundingBox();
    const bar = await tabs(page).boundingBox();
    expect((shown?.y ?? 0) + (shown?.height ?? 0)).toBeLessThanOrEqual(
      bar?.y ?? 0,
    );
  });

  test("phone: Move opens a sheet that says where each move lands, and the row moves where the reader is", async ({
    page,
  }) => {
    await open(page, "phone-projects");
    const move = phoneRow(page, "Kitchen").getByRole("button", {
      name: "Move Kitchen",
    });
    await move.tap();
    const sheet = page.getByRole("dialog", { name: "Kitchen" });
    await expect(sheet.getByRole("menuitem")).toHaveText([
      "Move upMove-in · Must",
      "Move downAfter Utilities and accounts",
    ]);
    await sheet.getByRole("menuitem", { name: "Move up" }).tap();
    await expect(toast(page, "Kitchen: Move-in · Must")).toBeVisible();
    await expect(
      page.getByRole("list", { name: "Must" }).nth(1).getByRole("listitem"),
    ).toContainText(["Roof", "Move in", "Kitchen"]);
    await expect(move).toBeFocused();
    // Clear of the toast, for the next press.
    const button = await move.boundingBox();
    const said = await toast(page, "Kitchen: Move-in · Must").boundingBox();
    expect((button?.y ?? 0) + (button?.height ?? 0)).toBeLessThanOrEqual(
      said?.y ?? 0,
    );
  });

  test("phone: a long title wraps to two lines and is cut", async ({
    page,
  }) => {
    await open(page, "phone-needs-you");
    const words = phoneRow(page, "Ask the city whether").locator(
      ".line-clamp-2",
    );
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
    await phoneRow(page, title).evaluate((el) =>
      el.scrollIntoView({ block: "center" }),
    );
    const top = await main.evaluate((el) => el.scrollTop);
    expect(top).toBeGreaterThan(100);
    await phoneRow(page, title).getByRole("link").tap();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
    await expect(recordPanel(page)).toHaveCount(0);
    expect(await main.evaluate((el) => el.scrollTop)).toBe(0);
    await expect(page.getByRole("heading", { level: 1 })).toBeFocused();

    await page.getByRole("button", { name: "Back to Tasks" }).tap();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Tasks");
    await expect(phoneRow(page, title)).toBeVisible();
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
        "Project",
        "Waits on",
        "Show details",
        "Notes",
        "Comes after",
        "History 4",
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
      "Comes after and places",
    ]);
    await expect(page.getByText("More: Book a start date")).toHaveCount(0);
  });

  test("phone: Show details shows the rest in place", async ({ page }) => {
    await open(page, "phone-record-details-open");
    await expect(
      page.getByRole("button", { name: "Hide details" }),
    ).toHaveAttribute("aria-expanded", "true");
    await expect(page.getByText("Firm due")).toBeVisible();
    await expect(
      page.getByRole("button", { name: /^Change Firm due: / }),
    ).toBeVisible();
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
    // The record's list-title look, not an uppercase label.
    await expect(also).toHaveCSS("text-transform", "none");
    const rows = page.getByRole("link", {
      name: /^(Inbox|Agent changes) \d+$/,
    });
    await expect(rows).toHaveCount(2);
    await expect(rows.first()).toHaveAttribute("href", /\/home\/captures/);
    await expect(rows.last()).toHaveAttribute("href", /\/home\/review/);
  });

  const TITLE = "Book a start date";
  const editor = (page: Page, label: string) =>
    page.getByRole("button", {
      name: `Change ${label}: ${TITLE}`,
      exact: true,
    });
  const row = (page: Page, label: string) =>
    page.locator("dl > div").filter({
      has: page.locator("dt", { hasText: new RegExp(`^${label}$`) }),
    });
  const sheet = (page: Page) => page.locator("dialog[open]");
  /** Taps a field's label: its words may be a link, with a press of its own. */
  const tapField = (page: Page, label: string) =>
    row(page, label).locator("dt").tap();

  test("phone: a tap on a field's row opens its editor, and a tap on its link the record", async ({
    page,
  }) => {
    await open(page, "phone-record");
    await page.locator("dt", { hasText: /^Due$/ }).tap();
    await expect(sheet(page).getByRole("grid")).toBeVisible();
    // A press on the backdrop leaves it, with focus on its button.
    await page.touchscreen.tap(195, 60);
    await expect(sheet(page)).toHaveCount(0);
    await expect(editor(page, "Due")).toBeFocused();
    await expect(toast(page, "not saved")).toHaveCount(0);
    await page.locator("dt", { hasText: /^Lead time/ }).tap();
    await expect(
      page.getByRole("textbox", { name: `Change Lead time (days): ${TITLE}` }),
    ).toBeFocused();
    await row(page, "Project").getByRole("link", { name: "Roof" }).tap();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Roof");
  });

  test("phone: a tap on the sheet's own words keeps it open, the empty part is in view, and a date left unfinished is told", async ({
    page,
  }) => {
    await open(page, "phone-record");
    await tapField(page, "Due");
    // No keyboard covers the month.
    await expect(sheet(page).getByRole("grid")).toBeInViewport({ ratio: 1 });
    await expect(
      sheet(page).getByRole("textbox", { name: "Due", exact: true }),
    ).not.toBeFocused();
    await sheet(page).locator('[data-day="2026-12-22"] button').tap();
    const why = sheet(page).getByRole("textbox", { name: "Why (needed)" });
    await expect(why).toBeFocused();
    const end = await why.boundingBox();
    expect((end?.y ?? 0) + (end?.height ?? 0)).toBeLessThanOrEqual(844 - 16);
    for (const part of [
      sheet(page).getByText("Why (needed)"),
      sheet(page).getByText("Source", { exact: true }),
      // The month's name lies under it.
      sheet(page).getByRole("navigation"),
    ]) {
      await part.tap();
      await expect(sheet(page)).toHaveCount(1);
    }
    expect(await fakeHome.writes(page)).toEqual([]);
    await page.touchscreen.tap(195, 20);
    await expect(sheet(page)).toHaveCount(0);
    await expect(
      toast(page, `${TITLE}: Due not saved: Why missing`),
    ).toBeVisible();

    await tapField(page, "Who");
    const options = sheet(page).getByRole("option");
    await expect(options.first()).toHaveText("No one");
    for (const height of await heights(page, "dialog [role=option]")) {
      expect(height).toBeGreaterThanOrEqual(44);
    }
    await sheet(page).getByRole("combobox").fill("zzz");
    await sheet(page).getByText("No matches").tap();
    await expect(sheet(page)).toHaveCount(1);
  });

  test("phone: a pencil ends each row that is edited, in one column, and no other", async ({
    page,
  }) => {
    await open(page, "phone-record-details-open");
    const rows = await page.locator("main dl > div").evaluateAll((els) =>
      els.map((el) => ({
        edited: !!el.querySelector("[aria-haspopup], textarea"),
        pencil: el.querySelector(":scope > svg")?.getBoundingClientRect().right,
      })),
    );
    const marked = rows.filter((r) => r.pencil !== undefined);
    expect(marked.length).toBeGreaterThan(5);
    expect(marked.length).toBeLessThan(rows.length);
    expect(rows.filter((r) => r.edited)).toEqual(marked);
    expect(new Set(marked.map((r) => r.pencil)).size).toBe(1);
  });

  test("phone: a status, a person and a date are edited in a sheet, and nothing under it moves", async ({
    page,
  }) => {
    await open(page, "phone-record");
    const opens = (label: string): Step => [
      `open ${label}`,
      async () => {
        await editor(page, label).tap();
        await expect(sheet(page)).toBeVisible();
      },
    ];
    const closed = (label: string, said: string): Step => [
      `${label} saved`,
      async () => {
        await expect(toast(page, `${TITLE}: ${said}`)).toBeVisible();
        await expect(sheet(page)).toHaveCount(0);
        await expect(editor(page, label)).toBeFocused();
      },
    ];
    const escapes = (label: string): Step => [
      `Escape ${label}`,
      async () => {
        await page.keyboard.press("Escape");
        await expect(sheet(page)).toHaveCount(0);
        await expect(editor(page, label)).toBeFocused();
      },
    ];
    const badge = editor(page, "Status").locator("../..");
    await expectStill(page, badge, [
      opens("Status"),
      escapes("Status"),
      opens("Status"),
    ]);
    // Saved, the badge is as wide as its new words, and its row holds them.
    await expectStill(page, badge.locator(".."), [
      [
        "pick a status",
        () => sheet(page).getByRole("menuitemradio", { name: "On hold" }).tap(),
      ],
      closed("Status", "On hold"),
    ]);
    await expectStill(page, row(page, "Due"), [
      opens("Due"),
      [
        "a day asks why",
        async () => {
          await sheet(page).locator('[data-day="2026-12-22"] button').tap();
          await expect(
            sheet(page).getByRole("textbox", { name: "Why (needed)" }),
          ).toBeFocused();
        },
      ],
      ["type", () => page.keyboard.type("They called")],
      escapes("Due"),
      [
        "Escape sent nothing",
        async () => {
          expect(await fakeHome.writes(page)).toHaveLength(1);
        },
      ],
      opens("Due"),
      [
        "a day, a why, and Enter",
        async () => {
          await sheet(page).locator('[data-day="2026-12-22"] button').tap();
          await expect(
            sheet(page).getByRole("textbox", { name: "Why (needed)" }),
          ).toBeFocused();
          await page.keyboard.type("They called");
          await page.keyboard.press("Enter");
        },
      ],
      closed("Due", "Dec 22"),
    ]);
    await expectStill(page, row(page, "Waits on"), [
      [
        "open Waits on",
        async () => {
          await tapField(page, "Waits on");
          await expect(sheet(page)).toBeVisible();
        },
      ],
      [
        "pick a party",
        () => sheet(page).getByRole("option", { name: "Bob" }).tap(),
      ],
      closed("Waits on", "Bob"),
    ]);
  });

  for (const [name, label, save] of [
    ["the title", /^Rename: /, "Enter"],
    ["a text field", `Change Lead time (days): ${TITLE}`, "Enter"],
    ["the notes", `Change Notes: ${TITLE}`, "ControlOrMeta+Enter"],
  ] as const) {
    test(`phone: ${name} is edited in place, and nothing moves`, async ({
      page,
    }) => {
      await open(page, "phone-record");
      const input = page.getByRole("textbox", { name: label });
      await input.evaluate((el) => el.scrollIntoView({ block: "center" }));
      await expectStill(page, input.locator(".."), [
        ["focus", () => input.focus()],
        ["type", () => page.keyboard.type("8")],
        ["Escape", () => page.keyboard.press("Escape")],
        ["type again", () => page.keyboard.type("8")],
        [
          "save",
          async () => {
            await page.keyboard.press(save);
            await expect(
              page.getByRole("button", { name: "Undo" }),
            ).toBeVisible();
          },
        ],
        [
          "Undo",
          async () => {
            await page.getByRole("button", { name: "Undo" }).tap();
            await expect(toast(page, `${TITLE}: undone`)).toBeVisible();
          },
        ],
      ]);
    });
  }

  test("phone: a firm's text, menu and list are edited, and nothing moves", async ({
    page,
  }) => {
    await open(page, "phone-record-party");
    const firm = "Summit Roofing";
    const trade = page.getByRole("textbox", { name: `Change Trade: ${firm}` });
    await expectStill(page, trade.locator(".."), [
      ["focus", () => trade.focus()],
      ["type", () => page.keyboard.type("8")],
      ["Escape", () => page.keyboard.press("Escape")],
    ]);
    for (const [label, pick, said] of [
      ["Kind", "Agency", "Agency"],
      ["Part of", "Oak Fence Co", "Oak Fence Co"],
    ]) {
      await expectStill(page, row(page, label), [
        [
          `open ${label}`,
          async () => {
            await tapField(page, label);
            await expect(sheet(page)).toBeVisible();
          },
        ],
        [
          `pick ${label}`,
          async () => {
            await sheet(page)
              .getByRole(label === "Kind" ? "menuitemradio" : "option", {
                name: pick,
              })
              .tap();
            await expect(toast(page, `${firm}: ${said}`)).toBeVisible();
            await expect(sheet(page)).toHaveCount(0);
          },
        ],
      ]);
    }
  });

  /** The px between a row and the toast under it. */
  const roomUnder = (line: Locator) =>
    line.evaluate((el) => {
      const toast = document.querySelector("[data-action=dismiss]")
        ?.parentElement as HTMLElement;
      return (
        toast.getBoundingClientRect().top - el.getBoundingClientRect().bottom
      );
    });

  test("phone: an Add row stays clear of the toast and the tabs as rows come", async ({
    page,
  }) => {
    await open(page, "phone-tasks");
    const add = page.getByRole("textbox", { name: "Add task" }).first();
    const line = add.locator("xpath=ancestor::li");
    const main = page.locator("#main-content");
    const top = () => main.evaluate((el) => el.scrollTop);
    await add.evaluate((el) => el.scrollIntoView({ block: "center" }));
    const before = await top();
    await add.tap();
    for (let n = 1; n <= 7; n++) {
      await page.keyboard.type(`Task ${n}`);
      await page.keyboard.press("Enter");
      await expect(toast(page, `Task ${n}: added`)).toBeVisible();
      await expect(
        line.locator("xpath=preceding-sibling::li[1]"),
      ).toContainText(`Task ${n}`);
      await expect.poll(() => roomUnder(line)).toBeGreaterThanOrEqual(8);
      if (n === 1) expect(await top()).toBe(before);
    }
    await expect(add).toBeFocused();

    // A list's last Add row, which has only the page's foot under it.
    await open(page, "home-people");
    const last = page.getByRole("textbox", { name: "Add agent" });
    await last.evaluate((el) => el.scrollIntoView({ block: "end" }));
    await last.tap();
    await page.keyboard.type("At the foot");
    await page.keyboard.press("Enter");
    await expect(toast(page, "At the foot: added")).toBeVisible();
    await expect
      .poll(() => roomUnder(last.locator("xpath=ancestor::li")))
      .toBeGreaterThanOrEqual(8);
  });

  test("phone: a scroll away before an Add's answer holds", async ({
    page,
  }) => {
    await open(page, "phone-tasks");
    const add = page.getByRole("textbox", { name: "Add task" }).first();
    const main = page.locator("#main-content");
    await fakeHome.slow(page, 300);
    await add.tap();
    await page.keyboard.type("Order tiles");
    await page.keyboard.press("Enter");
    const away = await main.evaluate((el) => {
      el.scrollTo({ top: 1200 });
      return el.scrollTop;
    });
    await expect(add).not.toBeInViewport();
    await expect(toast(page, "Order tiles: added")).toBeVisible();
    const row = page.locator("li[data-row-id]", { hasText: "Order tiles" });
    await expect(row).toBeAttached();
    // The row came above the view, which the browser keeps on what it shows.
    const height = (await row.boundingBox())?.height ?? 0;
    await page.evaluate(() => new Promise(requestAnimationFrame));
    expect([away, away + height]).toContain(
      await main.evaluate((el) => el.scrollTop),
    );
    await expect(add).not.toBeInViewport();
  });

  test("phone: a row added by the dialog is clear of the toast, and focus is on its Add", async ({
    page,
  }) => {
    await open(page, "add-dialog");
    const dialog = page.getByRole("dialog", { name: "Add task" });
    await dialog.getByRole("button", { name: "Cancel" }).tap();
    await page.getByRole("button", { name: "Add task" }).tap();
    await dialog.getByLabel("Title").fill("Order tiles");
    await dialog.getByLabel("Project").selectOption({ label: "Roof" });
    await dialog.getByRole("button", { name: "Add", exact: true }).tap();
    await expect(toast(page, "Order tiles: added")).toBeVisible();
    await expect(dialog).toHaveCount(0);
    const line = page.locator("li[data-row-id]", { hasText: "Order tiles" });
    await expect.poll(() => roomUnder(line)).toBeGreaterThanOrEqual(8);
    await expect(line).toBeInViewport({ ratio: 1 });
    await expect(page.getByRole("button", { name: "Add task" })).toBeFocused();
  });

  test("phone: an Add row is the field, and nothing moves as it opens", async ({
    page,
  }) => {
    await open(page, "phone-tasks");
    const add = page.getByRole("textbox", { name: "Add task" }).first();
    await add.evaluate((el) => el.scrollIntoView({ block: "center" }));
    await expectStill(page, add.locator(".."), [
      ["focus", () => add.tap()],
      ["type", () => page.keyboard.type("Order tiles")],
      [
        "leave",
        async () => {
          await add.blur();
          await expect(add).toHaveValue("Order tiles");
        },
      ],
      ["focus again", () => add.focus()],
      ["Escape", () => page.keyboard.press("Escape")],
    ]);
    expect(await add.evaluate((el) => getComputedStyle(el).fontSize)).toBe(
      "16px",
    );
    expect(await fakeHome.writes(page)).toEqual([]);
  });

  test("phone: every field a person types in is 16 px", async ({ page }) => {
    await open(page, "phone-record-details-open");
    const small = () =>
      page
        .locator("main textarea, dialog[open] input")
        .evaluateAll((els) =>
          els
            .filter(
              (el) => Number.parseFloat(getComputedStyle(el).fontSize) < 16,
            )
            .map((el) => el.getAttribute("aria-label") ?? el.id),
        );
    expect(await page.locator("main textarea").count()).toBe(3);
    expect(await small()).toEqual([]);
    for (const label of ["Due", "Who", "Firm due"]) {
      await tapField(page, label);
      expect(await sheet(page).locator("input").count()).toBeGreaterThan(0);
      expect(await small()).toEqual([]);
      await page.keyboard.press("Escape");
      await expect(sheet(page)).toHaveCount(0);
    }
  });

  for (const name of [
    "phone-tasks",
    "phone-projects",
    "phone-needs-you",
    "phone-captures",
    "phone-record",
    "phone-record-details-open",
    "phone-edit-date",
    "phone-record-decision",
    "phone-record-project",
    "phone-add",
    "phone-shell-more",
    "phone-move",
  ]) {
    test(`phone: ${name}: every control is a target of 44 px or more`, async ({
      page,
    }) => {
      await open(page, name);
      const short = await page
        .locator("main, [role=dialog]")
        .locator("a[href], button, main input, label:not([for])")
        .evaluateAll((els) =>
          els.flatMap((el) => {
            const { width, height } = el.getBoundingClientRect();
            return width > 0 && height < 44
              ? [`${el.textContent?.trim()}: ${Math.round(height)}`]
              : [];
          }),
        );
      expect(short).toEqual([]);
    });
  }

  test("phone: a row with no mark gives its title the mark's room", async ({
    page,
  }) => {
    await open(page, "phone-captures");
    const words = page.locator("li[data-row-id] .line-clamp-2").first();
    expect((await words.boundingBox())?.x).toBe(16);
  });

  test("phone: a record's lists mark a task at the phone list's 24 px", async ({
    page,
  }) => {
    await open(page, "phone-record");
    const marks = page
      .locator("section", {
        has: page.getByRole("heading", { name: "Comes after" }),
      })
      .locator("li .rounded-full");
    expect(await marks.count()).toBeGreaterThan(0);
    for (const box of await marks.evaluateAll((els) =>
      els.map((el) => el.getBoundingClientRect().width),
    )) {
      expect(box).toBe(24);
    }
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
