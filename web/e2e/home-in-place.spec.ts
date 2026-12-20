/**
 * Every Home write shows its change where the reader is: deep in a long list, with a
 * row open in the panel, the row the reader looks at holds its place within 1 px in
 * every frame, the scroll stays, focus stays (or is left on the page or the toast),
 * the URL and the open record stay, and no loading state shows. At laptop width, where
 * the panel leaves the list the least room.
 *
 * Needs, on a fresh database:
 *   1. The API:  AUTH__LOGIN_ATTEMPTS_PER_NAME=1000 \
 *                AUTH__LOGIN_ATTEMPTS_PER_ADDRESS=1000 \
 *                AUTH__LOGIN_ATTEMPTS_PER_NAME_EVERYWHERE=1000 uv run uvicorn src.interface.api.app:app --port 8021
 *   2. Vite:     BROWSER=none VITE_API_TARGET=http://localhost:8021 pnpm --prefix web exec vite --port 5194
 *   3. Run:      E2E_BASE_URL=http://localhost:5194 E2E_API_URL=http://localhost:8021 \
 *                  pnpm --prefix web exec playwright test e2e/home-in-place.spec.ts
 *
 * Everything is seeded through the API.
 */

import {
  type APIRequestContext,
  type BrowserContext,
  expect,
  type Locator,
  type Page,
  test,
} from "@playwright/test";
import {
  addItem,
  agentTool,
  DESKTOP,
  daysFromNow,
  expectInPlace,
  type FocusRule,
  groupHeader,
  homeRow,
  login,
  moveOver,
  openRow,
  personId,
  post,
  recordPanel,
  rowTitles,
  sendCapture,
  setupCouple,
  signedIn,
  startDrag,
  toast,
  tokenSecret,
} from "./helpers";

const WHY = { why: "Seeded for the test" };
const RUN = Date.now().toString(36).slice(-4);
/** Enough rows of each kind to scroll the list far past its first screen. */
const MANY = 40;
/** A date as a row words it names its month. */
const MONTH = /Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec/;

const pad = (i: number) => String(i).padStart(2, "0");
const t = (title: string) => `${title} (${RUN})`;
const task = (n: number) => t(`Task ${pad(n)}`);
const closed = (n: number) => t(`Closed ${pad(n)}`);
const idea = (n: number) => t(`Idea ${pad(n)}`);
const thought = (n: number) => t(`Thought ${pad(n)}`);
const filed = (n: number) => t(`Filed ${pad(n)}`);
const option = (n: number) => t(`Paint option ${pad(n)}`);

interface Seeded {
  alice: APIRequestContext;
  bob: APIRequestContext;
  /** The project of the tasks. */
  big: string;
  /** Task ids, by number. */
  tasks: Map<number, string>;
  decision: string;
}

let data: Seeded;

/**
 * Alice's house: a project of many tasks (one an overdue wait), one of many done tasks,
 * many proposals, captures to file and filed, an agent's run of writes on her tasks, and
 * a decision of many options.
 */
async function seed(): Promise<Seeded> {
  const anon = await setupCouple();
  const alice = await login("Alice");
  const aliceId = await personId(alice, "Alice");
  const item = (data: Record<string, unknown>) =>
    addItem(alice, { ...WHY, ...data });
  const project = (title: string) =>
    item({
      type: "project",
      title: t(title),
      fields: { owner_person_id: aliceId },
    });

  const firm = await post<{ id: string }>(alice, "/home/parties", {
    ...WHY,
    name: t("Roof Co"),
    kind: "firm",
  });
  const big = await project("Big project");
  const tasks = new Map<number, string>();
  for (let n = 1; n <= MANY; n++) {
    // Task 35 waits on the firm, asked a month ago: chasing it is its first action.
    const fields =
      n === 35
        ? { waiting_on_party_id: firm.id, asked_on: daysFromNow(-30) }
        : undefined;
    tasks.set(
      n,
      await item({ type: "task", title: task(n), parent_id: big, fields }),
    );
  }
  // An open project whose tasks are all done: its empty group holds its place among the
  // groups while a write moves its project in the server's order.
  const old = await project("Old project");
  for (let n = 1; n <= MANY; n++) {
    const id = await item({ type: "task", title: closed(n), parent_id: old });
    const res = await alice.patch(`/api/v1/home/items/${id}`, {
      data: { ...WHY, changes: { status: "done" } },
    });
    expect(res.ok(), await res.text()).toBe(true);
  }
  const ideas = await project("Ideas");
  for (let n = 1; n <= MANY; n++) {
    await item({
      type: "task",
      title: idea(n),
      parent_id: ideas,
      status: "proposed",
    });
  }

  const sync = await tokenSecret(alice, "sync");
  for (let n = 1; n <= MANY; n++) {
    await sendCapture(anon, sync, aliceId, thought(n));
    const id = await sendCapture(anon, sync, aliceId, filed(n));
    await post(alice, `/home/captures/${id}/file`, {
      type: "task",
      title: filed(n),
      parent_id: ideas,
    });
  }

  // The agent's run: one write on each task, for one reason.
  const agent = await tokenSecret(alice, "agent-write", aliceId);
  const tool = <T>(name: string, args: Record<string, unknown>) =>
    agentTool<T>(anon, agent, name, args);
  for (let n = 1; n <= MANY; n++) {
    const found = await tool<{ items: { ref: string; title: string }[] }>(
      "search_items",
      { query: task(n) },
    );
    await tool("update_item", {
      item: found.items.find((i) => i.title === task(n))?.ref,
      changes: { lead_time_days: n },
      why: t("Lead times from the quote"),
      source: "a quote",
      dry_run: false,
    });
  }

  const decision = await item({
    type: "decision",
    title: t("Paint color"),
    parent_id: big,
    fields: { owner_person_id: aliceId, pick: "one" },
  });
  for (let n = 1; n <= MANY; n++) {
    await item({ type: "option", title: option(n), parent_id: decision });
  }
  return { alice, bob: await login("Bob"), big, tasks, decision };
}

test.beforeAll(async () => {
  test.setTimeout(300_000);
  data = await seed();
});

const [LAPTOP] = DESKTOP;

test.describe("Home writes in place", () => {
  test.describe.configure({ mode: "serial" });
  let context: BrowserContext;
  let page: Page;

  test.beforeAll(async ({ browser }) => {
    context = await signedIn(browser, data.alice, LAPTOP);
    page = await context.newPage();
  });

  test.afterAll(async () => {
    await context.close();
  });

  const pane = () => page.locator("[data-home-pane]");

  /** A row by its id, so it stays the same row as the rows around it come and go. */
  async function fixed(row: Locator): Promise<Locator> {
    return page.locator(
      `tr[data-row-id="${await row.getAttribute("data-row-id")}"]`,
    );
  }

  /** The row just above `row`, which holds still when `row` leaves. */
  const above = (row: Locator) =>
    fixed(row.locator("xpath=preceding-sibling::tr[@data-row-id][1]"));

  /**
   * Puts a row in the middle of the pane, as a reader deep in the list, and waits for
   * the page to settle there (the panel opening refits the columns).
   */
  async function lookAt(row: Locator) {
    await row.evaluate((el) => el.scrollIntoView({ block: "center" }));
    const top = () => row.evaluate((el) => el.getBoundingClientRect().top);
    await expect
      .poll(async () => {
        const before = await top();
        await page.waitForTimeout(200);
        return (await top()) === before;
      })
      .toBe(true);
    await expect(row).toBeInViewport();
  }

  /** Checks one change in the pane, deep in the list: the `row` holds still. */
  function inPlace(
    name: string,
    row: Locator,
    focus: FocusRule,
    change: { act: () => Promise<void>; done: () => Promise<void> },
  ) {
    return expectInPlace(page, { scroller: pane(), row, focus, name }, change);
  }

  /** Saves a filled dialog by its button; the dialog closes. */
  async function save(dialog: Locator, button: string) {
    await dialog.getByRole("button", { name: button, exact: true }).click();
    await expect(dialog).toBeHidden();
  }

  /** Opens a list page with a row open in the panel, then looks at `deep`. */
  async function openDeep(path: string, open: string, deep: string) {
    await page.goto(path);
    await openRow(page, open);
    await lookAt(homeRow(page, deep));
    expect(await pane().evaluate((el) => el.scrollTop)).toBeGreaterThan(400);
  }

  test("Done from the circle, and its Undo from the toast and by the keyboard", async () => {
    await openDeep("/home/tasks", task(20), task(30));
    const held = await above(homeRow(page, task(30)));

    await inPlace("Done", held, "left", {
      act: () =>
        homeRow(page, task(30))
          .getByRole("button", { name: `Mark done: ${task(30)}` })
          .click(),
      done: async () => {
        await expect(toast(page, `${task(30)}: done`)).toBeVisible();
        await expect(homeRow(page, task(30))).toHaveCount(0);
      },
    });
    await inPlace("Undo from the toast", held, "own", {
      act: () =>
        page.getByRole("button", { name: "Undo", exact: true }).click(),
      done: async () => {
        await expect(toast(page, `${task(30)}: undone`)).toBeVisible();
        await expect(homeRow(page, task(30))).toBeVisible();
      },
    });
    // Undo gone, the toast keeps focus on its Close.
    await expect(
      page.getByRole("button", { name: "Close", exact: true }),
    ).toBeFocused();

    await homeRow(page, task(31))
      .getByRole("button", { name: `Mark done: ${task(31)}` })
      .click();
    await expect(toast(page, `${task(31)}: done`)).toBeVisible();
    await inPlace("Undo by the keyboard", held, "left", {
      act: () => page.keyboard.press("ControlOrMeta+z"),
      done: async () => {
        await expect(toast(page, `${task(31)}: undone`)).toBeVisible();
        await expect(homeRow(page, task(31))).toBeVisible();
      },
    });
  });

  test("a drag two slots down, and its Undo from the toast and by the keyboard", async () => {
    await openDeep("/home/tasks", task(20), task(30));
    const held = await fixed(homeRow(page, task(28)));
    const order = async () => {
      const all = await rowTitles(page);
      return all.slice(all.indexOf(task(29)) + 1, all.indexOf(task(33)));
    };
    const was = [task(30), task(31), task(32)];
    const now = [task(31), task(32), task(30)];
    const drag = {
      act: async () => {
        await startDrag(page, homeRow(page, task(30)));
        await moveOver(page, homeRow(page, task(32)), "lower");
        await page.mouse.up();
        // The row is there before the server answers.
        expect(await order()).toEqual(now);
      },
      done: async () => {
        await expect(toast(page, `${task(30)}: moved`)).toBeVisible();
        expect(await order()).toEqual(now);
      },
    };
    const undone = async () => {
      await expect(toast(page, `${task(30)}: undone`)).toBeVisible();
      await expect.poll(order).toEqual(was);
      await expect(
        page.getByRole("button", { name: "Sort again" }),
      ).toHaveCount(0);
    };

    await inPlace("Drag", held, "kept", drag);
    await inPlace("Undo a drag from the toast", held, "own", {
      act: () =>
        page.getByRole("button", { name: "Undo", exact: true }).click(),
      done: undone,
    });
    await inPlace("Drag again", held, "kept", drag);
    await inPlace("Undo a drag by the keyboard", held, "kept", {
      act: () => page.keyboard.press("ControlOrMeta+z"),
      done: undone,
    });
  });

  test("two Alt+Down presses, as one move", async () => {
    await openDeep("/home/tasks", task(20), task(30));
    const held = await fixed(homeRow(page, task(28)));
    const link = homeRow(page, task(30)).getByRole("link");
    await link.focus();
    await inPlace("Alt+Down twice", held, "kept", {
      act: async () => {
        await page.keyboard.press("Alt+ArrowDown");
        await page.keyboard.press("Alt+ArrowDown");
      },
      done: async () => {
        await expect(toast(page, `${task(30)}: moved`)).toBeVisible();
        const all = await rowTitles(page);
        expect(all.slice(all.indexOf(task(31)), all.indexOf(task(33)))).toEqual(
          [task(31), task(32), task(30)],
        );
      },
    });
    await expect(link).toBeFocused();
    // One Undo takes both back.
    await page.keyboard.press("ControlOrMeta+z");
    await expect(toast(page, `${task(30)}: undone`)).toBeVisible();
    const all = await rowTitles(page);
    expect(all.indexOf(task(30))).toBe(all.indexOf(task(29)) + 1);
  });

  test("Bob's move reaches Alice's open list in place, and Sort again takes it", async () => {
    await openDeep("/home/tasks", task(20), task(30));
    const held = await fixed(homeRow(page, task(28)));
    const before = await rowTitles(page);
    const again = page.getByRole("button", { name: "Sort again" });
    await homeRow(page, task(28)).getByRole("link").focus();
    await inPlace("Bob's move", held, "kept", {
      act: async () => {
        await post(data.bob, `/home/items/${data.tasks.get(32)}/reorder`, {
          group: { kind: "step", parent_id: data.big },
          before_id: data.tasks.get(30),
        });
      },
      done: () => expect(again).toBeVisible(),
    });
    expect(await rowTitles(page)).toEqual(before);
    await inPlace("Sort again", held, "own", {
      act: () => again.click(),
      done: () => expect(again).toHaveCount(0),
    });
    const all = await rowTitles(page);
    expect(all.slice(all.indexOf(task(29)), all.indexOf(task(31)))).toEqual([
      task(29),
      task(32),
      task(30),
    ]);
  });

  test("Reopen on Done", async () => {
    await page.goto("/home/tasks?view=done");
    await expect(homeRow(page, closed(1))).toBeAttached();
    const rows = page.locator("tr[data-row-id]");
    // With room below, so the row's leaving cannot pull the view.
    const target = await fixed(rows.nth(25));
    const held = await above(target);
    const title = (await target.locator("th[scope=row]").textContent()) ?? "";
    await openRow(
      page,
      (await rows.nth(2).locator("th[scope=row]").textContent()) ?? "",
    );
    await lookAt(target);

    await inPlace("Reopen", held, "left", {
      act: () =>
        target.getByRole("button", { name: `Reopen: ${title}` }).click(),
      done: async () => {
        await expect(toast(page, `${title}: reopened`)).toBeVisible();
        await expect(target).toHaveCount(0);
      },
    });
  });

  test("an Add in its row, deep in the list", async () => {
    await openDeep("/home/tasks", task(20), task(39));
    const add = page
      .locator("tbody", { has: groupHeader(page, t("Big project")) })
      .getByRole("textbox", { name: "Add task" });
    await lookAt(add);
    const added = t("Task 41");

    await add.click();
    await add.fill(added);
    await inPlace("Add", await fixed(homeRow(page, task(39))), "kept", {
      act: () => add.press("Enter"),
      done: async () => {
        await expect(toast(page, `${added}: added`)).toBeVisible();
        await expect(homeRow(page, added)).toBeVisible();
        await expect(add).toHaveValue("");
      },
    });
    await expect(add).toBeFocused();
  });

  test("a status in its cell deep in the list, and its Undo", async () => {
    const title = task(33);
    await openDeep("/home/tasks", task(20), title);
    const row = await fixed(homeRow(page, title));
    const status = row.getByRole("button", { name: `Change Status: ${title}` });
    await status.click();
    await inPlace("Status", row, "kept", {
      act: () => page.getByRole("menuitemradio", { name: "On hold" }).click(),
      done: async () => {
        await expect(toast(page, `${title}: On hold`)).toBeVisible();
        await expect(row).toContainText("On hold");
      },
    });
    await expect(status).toBeFocused();
    await inPlace("Undo of the status", row, "kept", {
      act: () => page.keyboard.press("ControlOrMeta+z"),
      done: async () => {
        await expect(toast(page, `${title}: undone`)).toBeVisible();
        await expect(row).not.toContainText("On hold");
      },
    });
  });

  test("the chase in one press, and a date in the panel", async () => {
    await openDeep("/home/tasks", task(35), task(35));
    const row = await fixed(homeRow(page, task(35)));
    const panel = recordPanel(page);

    await inPlace("Chased today", row, "own", {
      act: () => panel.getByRole("button", { name: "Chased today" }).click(),
      // Asked today, the wait is no longer late: chasing leaves the first place.
      done: async () => {
        await expect(toast(page, `${task(35)}: chased`)).toBeVisible();
        await expect(
          panel.getByRole("button", { name: "Chased today" }),
        ).toHaveCount(0);
      },
    });
    // Its button gone, focus stays in the panel, on the record's title.
    await expect(panel.getByRole("heading", { level: 2 })).toBeFocused();

    const due = panel.getByRole("button", { name: `Change Due: ${task(35)}` });
    await due.click();
    const layer = page.getByRole("dialog", { name: `Change Due: ${task(35)}` });
    await layer.getByLabel("Due", { exact: true }).fill(daysFromNow(9));
    await layer.getByLabel("Source").fill("the plan");
    const why = layer.getByLabel("Why (needed)");
    if (await why.count()) await why.fill("Set for the test");
    await inPlace("A date", row, "own", {
      act: () => page.keyboard.press("Enter"),
      done: () => expect(row).toContainText(MONTH),
    });
    await expect(due).toBeFocused();
  });

  test("another person's change while I type keeps my text and my place", async () => {
    const title = task(36);
    await openDeep("/home/tasks", title, title);
    const row = await fixed(homeRow(page, title));
    const panel = recordPanel(page);
    const name = panel.getByRole("textbox", { name: `Rename: ${title}` });
    await name.click();
    await name.fill(`${title} and paint it`);
    await inPlace("Another's change", row, "kept", {
      act: async () => {
        const res = await data.bob.patch(
          `/api/v1/home/items/${data.tasks.get(36)}`,
          { data: { ...WHY, changes: { status: "on_hold" } } },
        );
        expect(res.ok(), await res.text()).toBe(true);
      },
      done: () => expect(row).toContainText("On hold"),
    });
    await expect(name).toBeFocused();
    await expect(name).toHaveValue(`${title} and paint it`);
    await page.keyboard.press("Escape");
    await expect(name).toHaveValue(title);
  });

  test("Yes on Needs you, and its Undo", async () => {
    await openDeep("/home/needs-you", idea(3), idea(25));
    const held = await above(homeRow(page, idea(25)));

    await inPlace("Yes", held, "left", {
      act: () =>
        homeRow(page, idea(25))
          .getByRole("button", { name: `Yes: ${idea(25)}` })
          .click(),
      done: async () => {
        await expect(toast(page, `${idea(25)}: yes`)).toBeVisible();
        await expect(homeRow(page, idea(25))).toHaveCount(0);
      },
    });
    await inPlace("Undo of Yes", held, "own", {
      act: () =>
        page.getByRole("button", { name: "Undo", exact: true }).click(),
      done: async () => {
        await expect(toast(page, `${idea(25)}: undone`)).toBeVisible();
        await expect(homeRow(page, idea(25))).toBeVisible();
      },
    });
    await expect(
      page.getByRole("button", { name: "Close", exact: true }),
    ).toBeFocused();
  });

  test("File on Inbox, and a filed one's Undo", async () => {
    await page.goto("/home/captures");
    await lookAt(homeRow(page, thought(25)));
    const held = await above(homeRow(page, thought(25)));
    await homeRow(page, thought(25))
      .getByRole("button", { name: `File: ${thought(25)}` })
      .click();
    const file = page.getByRole("dialog");
    await file.getByLabel("Project").selectOption({ label: t("Big project") });
    await inPlace("File", held, "left", {
      act: () => save(file, "File"),
      done: async () => {
        await expect(toast(page, `${thought(25)}: filed`)).toBeVisible();
        await expect(homeRow(page, thought(25))).toHaveCount(0);
      },
    });

    await page.goto("/home/captures?view=filed");
    const rows = page.locator("tr[data-row-id]");
    await expect(rows.nth(30)).toBeAttached();
    const target = await fixed(rows.nth(30));
    const left = await above(target);
    const text = (await target.locator("th[scope=row]").textContent()) ?? "";
    await lookAt(target);
    await inPlace("Undo a filing", left, "left", {
      act: () => target.getByRole("button", { name: `Undo: ${text}` }).click(),
      done: () => expect(target).toHaveCount(0),
    });
  });

  test("an agent change's Undo", async () => {
    await page.goto("/home/review");
    await groupHeader(page, t("Lead times from the quote")).click();
    const rows = page.locator("tr[data-row-id]");
    await expect(rows.nth(MANY - 1)).toBeAttached();
    await openRow(
      page,
      (await rows.nth(2).locator("th[scope=row]").textContent()) ?? "",
    );
    const row = await fixed(rows.nth(20));
    const held = await above(row);
    await lookAt(row);

    await inPlace("Undo an agent change", held, "left", {
      act: () => row.getByRole("button", { name: /^Undo: / }).click(),
      done: () => expect(row).toHaveCount(0),
    });
  });

  test("Bob's change reaches Alice's open list in place, and Sort again shows", async () => {
    await openDeep("/home/tasks?sort=due", task(20), task(28));
    const row = await fixed(homeRow(page, task(28)));
    await row.getByRole("link", { name: task(28) }).focus();

    await inPlace("Bob's date", row, "kept", {
      act: async () => {
        const res = await data.bob.put(
          `/api/v1/home/items/${data.tasks.get(28)}/dates/finish`,
          { data: { ...WHY, value: daysFromNow(2), source: "a call" } },
        );
        expect(res.ok(), await res.text()).toBe(true);
      },
      done: async () => {
        await expect(row).toContainText(MONTH, { timeout: 2000 });
        await expect(
          page.getByRole("button", { name: "Sort again" }),
        ).toBeVisible();
      },
    });
  });

  test("Choose on a decision's page", async () => {
    await page.goto(`/home/decisions/${data.decision}`);
    // The page's one scroller: the one that holds the options.
    const scroller = page.locator("main .overflow-y-auto", {
      has: page.getByRole("heading", { name: "Options" }),
    });
    const pick = page.getByRole("radio", { name: option(20) });
    const row = page.getByRole("listitem").filter({ hasText: option(20) });
    await lookAt(row);
    await pick.check();

    await page.getByRole("button", { name: "Choose", exact: true }).click();
    const dialog = page.getByRole("dialog", { name: "Choose" });
    await dialog.getByLabel(/^Why/).fill("Set for the test");
    await expectInPlace(
      page,
      { scroller, row, focus: "own", name: "Choose" },
      {
        act: () => save(dialog, "Record the choice"),
        done: () => expect(row).toContainText("Chosen"),
      },
    );
    // Choose gone, focus stays on the page, on the record's title.
    await expect(page.getByRole("heading", { level: 1 })).toBeFocused();
  });
});
