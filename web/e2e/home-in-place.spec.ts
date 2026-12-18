/**
 * Every Home write shows its change where the reader is: the scroll stays, the row
 * stays in view, focus stays (or is on the toast, or left with its control), the URL
 * stays, and no loading state shows. At phone width and a wide laptop width.
 *
 * Needs, on a fresh database:
 *   1. The API:  AUTH__LOGIN_ATTEMPTS_PER_NAME=1000 \
 *                AUTH__LOGIN_ATTEMPTS_PER_ADDRESS=1000 \
 *                AUTH__LOGIN_ATTEMPTS_PER_NAME_EVERYWHERE=1000 uv run uvicorn src.interface.api.app:app --port 8021
 *   2. Vite:     BROWSER=none VITE_API_TARGET=http://localhost:8021 pnpm --prefix web exec vite --port 5194
 *   3. Run:      E2E_BASE_URL=http://localhost:5194 E2E_API_URL=http://localhost:8021 \
 *                  pnpm --prefix web exec playwright test e2e/home-in-place.spec.ts
 *
 * Everything is seeded through the API, per width, named with the width.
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
  daysFromNow,
  login,
  PASSWORD,
  personId,
  post,
  section,
  setupCouple,
  signedIn,
} from "./helpers";

const WIDTHS = [
  { name: "phone", width: 390, height: 844 },
  { name: "laptop", width: 1440, height: 900 },
] as const;

const MCP_VERSION = "2026-07-28";
const WHY = "Seeded for the test";
const TASKS = 30;
const CAPTURES = 20;
const AGENT_CHANGES = 12;
/** A date as a row words it names its month. */
const MONTH = /Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec/;

interface People {
  alice: APIRequestContext;
  bob: APIRequestContext;
  aliceId: string;
  bobId: string;
  anon: APIRequestContext;
  agentSecret: string;
  syncSecret: string;
}

let people: People;

test.beforeAll(async () => {
  const anon = await setupCouple();
  const alice = await login("Alice");
  const bob = await login("Bob");
  const aliceId = await personId(alice, "Alice");
  const bobId = await personId(alice, "Bob");
  const token = (role: string) =>
    post<{ secret: string }>(alice, "/tokens", {
      current_password: PASSWORD,
      name: `${role}-${Date.now()}-${Math.floor(Math.random() * 1e6)}`,
      role,
      for_person_id: role === "agent-write" ? aliceId : undefined,
    });
  people = {
    alice,
    bob,
    aliceId,
    bobId,
    anon,
    agentSecret: (await token("agent-write")).secret,
    syncSecret: (await token("sync")).secret,
  };
});

/** One MCP tool call as Alice's agent. */
async function tool(name: string, args: Record<string, unknown>) {
  const res = await people.anon.post("/mcp", {
    headers: {
      Authorization: `Bearer ${people.agentSecret}`,
      "MCP-Protocol-Version": MCP_VERSION,
      "Mcp-Method": "tools/call",
      "Mcp-Name": name,
      Accept: "application/json, text/event-stream",
    },
    data: {
      jsonrpc: "2.0",
      id: 1,
      method: "tools/call",
      params: {
        name,
        arguments: args,
        _meta: {
          "io.modelcontextprotocol/protocolVersion": MCP_VERSION,
          "io.modelcontextprotocol/clientCapabilities": {},
        },
      },
    },
  });
  expect(res.status(), await res.text()).toBe(200);
  const body = await res.json();
  const payload = JSON.parse(body.result.content[0].text);
  expect(body.result.isError ?? false, JSON.stringify(payload)).toBe(false);
  return payload;
}

interface Seeded {
  project: string;
  tasks: string[];
  chosen: string;
  confirm: string;
  captures: string[];
  t: (title: string) => string;
}

const pad = (i: number) => String(i).padStart(2, "0");

async function seed(tag: string): Promise<Seeded> {
  const { alice, bob, aliceId } = people;
  const t = (title: string) => `${title} (${tag})`;
  const item = (data: Record<string, unknown>, as = alice) =>
    post(as, "/home/items", { why: WHY, ...data });
  const project = await item({
    type: "project",
    title: t("Big project"),
    fields: { owner_person_id: aliceId },
  });
  // More projects, so the overview runs on below its captures.
  for (let i = 1; i <= 10; i++) {
    await item({
      type: "project",
      title: t(`Side project ${pad(i)}`),
      fields: { owner_person_id: aliceId },
    });
  }
  // Waiting holds more than a fold before Task 26 joins it, after these.
  const blocker = await item({
    type: "task",
    title: t("Get the permit"),
    parent_id: project,
  });
  for (let i = 1; i <= 6; i++) {
    const waits = await item({
      type: "task",
      title: t(`Waits ${pad(i)}`),
      parent_id: project,
    });
    await post(alice, `/home/items/${waits}/blockers`, {
      blocker_id: blocker,
      why: WHY,
    });
  }
  const tasks: string[] = [];
  for (let i = 1; i <= TASKS; i++) {
    tasks.push(
      await item({
        type: "task",
        title: t(`Task ${pad(i)}`),
        parent_id: project,
      }),
    );
  }
  for (const idea of ["Idea yes", "Idea no"]) {
    await item({
      type: "task",
      title: t(idea),
      parent_id: project,
      status: "proposed",
    });
  }
  // Two decisions of many options: one Alice chooses on the page, one Bob chose
  // for Alice to confirm.
  const decision = async (title: string, decided_by?: string) => {
    const id = await item({
      type: "decision",
      title: t(title),
      parent_id: project,
      fields: { owner_person_id: aliceId, pick: "one", decided_by },
    });
    const options: string[] = [];
    for (let i = 1; i <= 20; i++) {
      options.push(
        await item({
          type: "option",
          title: t(`${title} option ${pad(i)}`),
          parent_id: id,
        }),
      );
    }
    return { id, options };
  };
  const chosen = await decision("Paint color");
  const confirm = await decision("Floor finish", "both");
  await post(bob, `/home/decisions/${confirm.id}/choose`, {
    option_ids: [confirm.options[11]],
    why: t("Bob likes it"),
  });
  const captures: string[] = [];
  for (let i = 1; i <= CAPTURES; i++) {
    const res = await people.anon.post("/api/ext/v1/notices/captures", {
      headers: { Authorization: `Bearer ${people.syncSecret}` },
      data: {
        person_id: aliceId,
        event_id: `${tag}-${i}-${Date.now()}`,
        text: t(`Thought ${pad(i)}`),
        at: new Date().toISOString(),
      },
    });
    expect(res.ok(), await res.text()).toBe(true);
    captures.push((await res.json()).id);
  }
  // Bob dismisses one of Alice's captures, so she has one to undo.
  await post(bob, `/home/captures/${captures[0]}/dismiss`, {
    reason: t("Already done"),
  });
  for (let i = 1; i <= AGENT_CHANGES; i++) {
    const found = (await tool("search_items", {
      query: t(`Task ${pad(i)}`),
    })) as { items: { ref: string; title: string }[] };
    const ref = found.items.find((x) => x.title === t(`Task ${pad(i)}`))?.ref;
    await tool("update_item", {
      item: ref,
      changes: { lead_time_days: i },
      why: t(`Agent note ${pad(i)}`),
      source: "a quote",
      dry_run: false,
    });
  }
  return {
    project,
    tasks,
    chosen: chosen.id,
    confirm: confirm.id,
    captures,
    t,
  };
}

// -- Measuring one write --

/** What the reader has focused, in words that survive a row's remount. */
function focusOf(page: Page) {
  return page.evaluate(() => {
    const a = document.activeElement;
    if (!a || a === document.body) return "body";
    // The toast's buttons sit beside its live region.
    if (a.parentElement?.querySelector(':scope > [role="status"]')) {
      return "toast";
    }
    // Its words and its row's id: a rename changes its label, a remount the node.
    return `${a.textContent?.trim()} in ${a.closest("li")?.id ?? "no row"}`;
  });
}

interface Watch {
  scrolls: number[];
  anchors: number[];
  loading: boolean;
  on: boolean;
}

/**
 * Watches each frame: main's scroll, where `anchor` sits on screen, and whether a
 * loading state shows.
 */
async function startWatching(anchor: Locator) {
  await anchor.evaluate((el) => {
    const w = window as unknown as { watch: Watch };
    const main = document.querySelector("main") as HTMLElement;
    w.watch = { scrolls: [], anchors: [], loading: false, on: true };
    const tick = () => {
      if (!w.watch.on) return;
      w.watch.scrolls.push(main.scrollTop);
      w.watch.anchors.push(el.getBoundingClientRect().top);
      // A spinner outside a button is a loading state, not a button's own.
      w.watch.loading ||= [...main.querySelectorAll(".animate-spin")].some(
        (s) => !s.closest("button"),
      );
      requestAnimationFrame(tick);
    };
    tick();
  });
}

function stopWatching(page: Page) {
  return page.evaluate(() => {
    const w = window as unknown as { watch: Watch };
    w.watch.on = false;
    return w.watch;
  });
}

const drift = (values: number[]) =>
  Math.max(...values.map((v) => Math.abs(v - values[0])));

/** Puts `row` in the middle of the screen, as a reader deep in the page. */
async function lookAt(row: Locator) {
  await row.evaluate((el) => el.scrollIntoView({ block: "center" }));
  await row.page().waitForTimeout(150);
}

type FocusRule =
  /** The same control has focus after, remounted or not. */
  | "kept"
  /** The control left with its row: focus is on the page or the toast. */
  | "left"
  /** The caller checks focus itself. */
  | "own";

/**
 * Runs `act`, waits for `done`, then checks the write was shown in place: in every
 * frame `anchor`, a row in view that the write leaves in place, stayed within 1 px on
 * screen; `row` (when given) is in view; focus follows `focus`; the URL is unchanged;
 * and no loading state showed. Main's scroll may change only by what the browser's
 * scroll anchoring adds when content above the view grows or shrinks (a project's bar
 * appearing, say); that holds the anchor still, which the anchor check proves.
 */
async function inPlace(
  page: Page,
  name: string,
  {
    act,
    done,
    anchor,
    row,
    focus,
  }: {
    act: () => Promise<void>;
    done: () => Promise<void>;
    anchor: Locator;
    row?: Locator;
    focus: FocusRule;
  },
) {
  const url = page.url();
  await startWatching(anchor);
  await act();
  const focusBefore = await focusOf(page);
  await done();
  // Let the refetch and any live event land.
  await page.waitForTimeout(1200);
  const watched = await stopWatching(page);
  test.info().annotations.push({
    type: "in place",
    description: `${name}: scroll drift ${drift(watched.scrolls)} px, anchor drift ${drift(watched.anchors)} px`,
  });
  expect(
    drift(watched.anchors),
    `${name}: the view moved (${watched.scrolls
      .map((v, i) => `${v}/${watched.anchors[i]}`)
      .filter((v, i, all) => i === 0 || v !== all[i - 1])
      .join(" ")})`,
  ).toBeLessThanOrEqual(1);
  expect(watched.loading, `${name}: a loading state showed`).toBe(false);
  expect(page.url(), `${name}: the URL changed`).toBe(url);
  if (row) await expect(row, `${name}: the row left the view`).toBeInViewport();
  const focusAfter = await focusOf(page);
  if (focus === "kept") {
    expect(focusAfter, `${name}: focus moved`).toBe(focusBefore);
  } else if (focus === "left") {
    expect(["body", "toast"], `${name}: focus moved`).toContain(focusAfter);
  }
}

const toast = (page: Page) => page.getByRole("status").filter({ hasText: /./ });

async function dismissToast(page: Page) {
  const dismiss = page.getByRole("button", { name: "Dismiss" });
  if (await dismiss.count()) await dismiss.click();
}

for (const vp of WIDTHS) {
  test.describe(`Home writes in place at ${vp.name} width`, () => {
    test.describe.configure({ mode: "serial" });
    let data: Seeded;
    let context: BrowserContext;
    let page: Page;
    const size = { width: vp.width, height: vp.height };

    test.beforeAll(async ({ browser }) => {
      test.setTimeout(120_000);
      data = await seed(vp.name);
      context = await signedIn(browser, people.alice, size);
      page = await context.newPage();
    });

    test.afterAll(async () => {
      await context.close();
    });

    /** A task's row on the project page, by its number. */
    const task = (n: number) =>
      page
        .locator("main li")
        .filter({
          has: page.getByRole("button", {
            name: data.t(`Task ${pad(n)}`),
            exact: true,
          }),
        })
        .first();

    async function openProject() {
      await page.goto(`/home/projects/${data.project}`);
      const next = section(page, "Next");
      await next.getByRole("button", { name: /^Show \d+ more$/ }).click();
      await expect(task(TASKS)).toBeVisible();
    }

    /** Opens a task's row and returns its row action by name. */
    async function rowAction(n: number, action: string) {
      const row = task(n);
      await lookAt(row);
      const title = row.getByRole("button", {
        name: data.t(`Task ${pad(n)}`),
        exact: true,
      });
      if ((await title.getAttribute("aria-expanded")) !== "true") {
        await title.click();
      }
      return row.getByRole("button", {
        name: `${action}: ${data.t(`Task ${pad(n)}`)}`,
      });
    }

    test("one-tap writes on the project page stay in place", async () => {
      test.setTimeout(90_000);
      await openProject();

      // Done: the row leaves Next; the rows around it stay where they were.
      let row = task(20);
      await lookAt(row);
      const after = task(21);
      await inPlace(page, "Done", {
        act: () => row.getByRole("button", { name: /^Done: / }).click(),
        done: () =>
          expect(toast(page)).toContainText(
            `Marked done: ${data.t("Task 20")}.`,
          ),
        anchor: task(19),
        row: after,
        focus: "left",
      });
      await expect(page.getByRole("button", { name: "Undo" })).toBeFocused();

      // Undo from the toast: the task comes back to its own place.
      await inPlace(page, "Undo in the toast", {
        act: () => page.getByRole("button", { name: "Undo" }).click(),
        done: () => expect(toast(page)).toContainText("is open again."),
        anchor: task(19),
        row: task(20),
        focus: "kept",
      });
      await expect(
        task(19).locator("xpath=following-sibling::li[1]"),
      ).toContainText(data.t("Task 20"));
      await dismissToast(page);

      // Done again, then Ctrl+Z undoes it.
      row = task(18);
      await lookAt(row);
      await row.getByRole("button", { name: /^Done: / }).click();
      await expect(toast(page)).toContainText(
        `Marked done: ${data.t("Task 18")}.`,
      );
      await page.locator("main").evaluate((m) => m.scrollBy(0, 0));
      await inPlace(page, "Ctrl+Z", {
        act: () => page.keyboard.press("ControlOrMeta+z"),
        done: () => expect(toast(page)).toContainText("is open again."),
        anchor: task(17),
        row: task(18),
        focus: "left",
      });
      await dismissToast(page);

      // Yes and No on proposals.
      for (const [idea, answer] of [
        ["Idea yes", "Yes"],
        ["Idea no", "No"],
      ] as const) {
        const proposal = page
          .locator("main li")
          .filter({ hasText: data.t(idea) })
          .first();
        await lookAt(proposal);
        await inPlace(page, answer, {
          act: () =>
            proposal
              .getByRole("button", { name: `${answer}: ${data.t(idea)}` })
              .click(),
          done: () => expect(toast(page)).toContainText(data.t(idea)),
          anchor: page.locator("#home-next"),
          focus: "left",
        });
        await dismissToast(page);
      }
    });

    test("dialog writes on the project page stay in place", async () => {
      test.setTimeout(90_000);
      await openProject();

      // Change: rename a deep task.
      let open = await rowAction(22, "Change");
      await inPlace(page, "Change", {
        act: async () => {
          await open.click();
          const dialog = page.getByRole("dialog");
          await dialog.getByLabel("Title").fill(data.t("Task 22 renamed"));
          await dialog.getByRole("button", { name: "Save changes" }).click();
          await expect(dialog).toBeHidden();
        },
        done: () =>
          expect(page.locator("main")).toContainText(data.t("Task 22 renamed")),
        anchor: task(21),
        row: page
          .locator("main li")
          .filter({ hasText: data.t("Task 22 renamed") })
          .first(),
        focus: "kept",
      });

      // Dates: a date soon sends the task to the top of the server's order; it stays.
      open = await rowAction(24, "Dates");
      await inPlace(page, "Dates", {
        act: async () => {
          await open.click();
          const dialog = page.getByRole("dialog");
          await dialog.getByLabel("Date", { exact: true }).fill(daysFromNow(3));
          await dialog.getByLabel(/^Source/).fill("the plan");
          await dialog.getByLabel(/^Why/).fill("testing");
          await dialog.getByRole("button", { name: "Save the date" }).click();
          await expect(dialog).toBeHidden();
        },
        done: () => expect(task(24)).toContainText(MONTH),
        anchor: task(23),
        row: task(24),
        focus: "kept",
      });
      await expect(
        section(page, "Next").getByRole("button", { name: "Sort again" }),
      ).toBeVisible();

      // Blockers: a blocked task moves to Waiting, behind its fold; the scroll stays,
      // and focus returns to the row in its new place, which shows.
      open = await rowAction(26, "Blockers and places");
      await inPlace(page, "Blockers and places", {
        act: async () => {
          await open.click();
          const dialog = page.getByRole("dialog");
          await dialog.getByLabel(/^Why/).fill("testing");
          await dialog
            .getByLabel("Add a blocker")
            .selectOption({ label: data.t("Task 01") });
          await dialog
            .getByRole("button", { name: "Add", exact: true })
            .first()
            .click();
          await expect(dialog).toContainText(data.t("Task 01"));
          await dialog.getByRole("button", { name: "Close" }).click();
          await expect(dialog).toBeHidden();
        },
        done: () =>
          expect(section(page, "Waiting")).toContainText(data.t("Task 26")),
        anchor: task(25),
        focus: "kept",
      });
      await expect(
        section(page, "Waiting").getByRole("button", {
          name: `Blockers and places: ${data.t("Task 26")}`,
        }),
      ).toBeFocused();
    });

    test("a live change from a second page stays in place", async ({
      browser,
    }) => {
      await openProject();
      const bobContext = await signedIn(browser, people.bob, size);
      const row = task(28);
      await lookAt(row);
      // The reader is on the row the other person changes.
      await row
        .getByRole("button", { name: data.t("Task 28"), exact: true })
        .focus();
      await inPlace(page, "Live date from Bob", {
        act: async () => {
          const res = await bobContext.request.put(
            `/api/v1/home/items/${data.tasks[27]}/dates/finish`,
            { data: { value: daysFromNow(2), source: "a call", why: WHY } },
          );
          expect(res.ok(), await res.text()).toBe(true);
        },
        done: () => expect(row).toContainText(MONTH),
        anchor: task(27),
        row,
        focus: "kept",
      });
      await expect(
        section(page, "Next").getByRole("button", { name: "Sort again" }),
      ).toBeVisible();
      await bobContext.close();
    });

    test("decision writes stay in place", async () => {
      // Record a choice, on a long page of options.
      await page.goto(`/home/decisions/${data.chosen}`);
      const option = page.getByRole("radio", {
        name: data.t("Paint color option 15"),
      });
      await option.check();
      const record = page.getByRole("button", { name: "Record a choice" });
      await lookAt(record);
      await inPlace(page, "Record a choice", {
        act: async () => {
          await record.click();
          const dialog = page.getByRole("dialog");
          await dialog.getByLabel(/^Why/).fill("testing");
          await dialog
            .getByRole("button", { name: "Record the choice" })
            .click();
          await expect(dialog).toBeHidden();
        },
        done: () =>
          expect(page.locator("main")).toContainText(
            `Chose ${data.t("Paint color option 15")}`,
          ),
        anchor: page.locator("h1"),
        focus: "left",
      });

      // Confirm the other's choice: focus goes to the outcome, without a scroll.
      await page.goto(`/home/decisions/${data.confirm}`);
      const confirm = page.getByRole("button", { name: "Confirm" });
      await lookAt(confirm);
      await inPlace(page, "Confirm", {
        act: async () => {
          await confirm.click();
          const dialog = page.getByRole("dialog");
          const why = dialog.getByLabel(/^Why/);
          if (await why.count()) await why.fill("testing");
          await dialog.getByRole("button", { name: /^Confirm/ }).click();
          await expect(dialog).toBeHidden();
        },
        done: () => expect(confirm).toBeHidden(),
        anchor: page.locator("h1"),
        focus: "own",
      });
      await expect(page.locator("main [tabindex='-1']:focus")).toContainText(
        data.t("Floor finish option 12"),
      );
    });

    test("capture writes on the overview stay in place", async () => {
      test.setTimeout(60_000);
      await page.goto("/home");
      const captured = section(page, "Captured");
      const capture = (n: number) =>
        captured
          .getByRole("listitem")
          .filter({ hasText: data.t(`Thought ${pad(n)}`) })
          .first();
      await expect(capture(CAPTURES)).toBeVisible();
      await section(page, "Projects")
        .getByRole("button", { name: /^Show \d+ more$/ })
        .click();

      // File one as a task.
      let row = capture(12);
      await lookAt(row);
      await inPlace(page, "File a capture", {
        act: async () => {
          await row.getByRole("button", { name: "File it" }).click();
          const dialog = page.getByRole("dialog");
          await dialog
            .getByLabel("Project")
            .selectOption({ label: data.t("Big project") });
          await dialog
            .getByRole("button", { name: "File the capture" })
            .click();
          await expect(dialog).toBeHidden();
        },
        done: () => expect(captured).not.toContainText(data.t("Thought 12")),
        anchor: capture(11),
        row: capture(13),
        focus: "left",
      });

      // Dismiss one.
      row = capture(14);
      await lookAt(row);
      await inPlace(page, "Dismiss a capture", {
        act: async () => {
          await row.getByRole("button", { name: "Dismiss" }).click();
          const dialog = page.getByRole("dialog");
          await dialog.getByLabel(/^Reason/).fill("Not needed");
          await dialog
            .getByRole("button", { name: "Dismiss the capture" })
            .click();
          await expect(dialog).toBeHidden();
        },
        done: () => expect(captured).not.toContainText(data.t("Thought 14")),
        anchor: capture(13),
        row: capture(15),
        focus: "left",
      });

      // Undo the one Bob dismissed for Alice. It comes back above the view, so the
      // browser's scroll anchoring moves the scroll to hold the view still; the page
      // runs on below, so that move is not cut short at the page's end.
      const handled = captured
        .getByRole("listitem")
        .filter({ hasText: data.t("Already done") });
      await lookAt(handled);
      const neighbour = capture(CAPTURES);
      await inPlace(page, "Undo a handled capture", {
        act: () => handled.getByRole("button", { name: "Undo" }).click(),
        done: () => expect(handled).toHaveCount(0),
        anchor: neighbour,
        row: neighbour,
        focus: "left",
      });
    });

    test("an agent change's Undo stays in place", async () => {
      await page.goto("/home/review");
      const agent = section(page, "Agent changes on your items");
      const change = (n: number) =>
        agent
          .getByRole("listitem")
          .filter({ hasText: data.t(`Agent note ${pad(n)}`) })
          .first();
      await expect(change(1)).toBeVisible();
      const row = change(5);
      await lookAt(row);
      await inPlace(page, "Undo an agent change", {
        act: () => row.getByRole("button", { name: "Undo" }).click(),
        done: () => expect(agent).not.toContainText(data.t("Agent note 05")),
        // Newest first: 6 sits above the change undone, 4 below it.
        anchor: change(6),
        row: change(4),
        focus: "left",
      });
    });
  });
}
