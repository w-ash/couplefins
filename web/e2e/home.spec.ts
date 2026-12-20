/**
 * The Home pages end to end at laptop and wide widths, against a running app: the menu,
 * the Tasks controls, the record panel and its URLs, each kind's record page, and the
 * writes on Inbox, a project, and a decision. Each page passes axe light and dark.
 *
 * Needs, on a fresh database:
 *   1. The API:  AUTH__LOGIN_ATTEMPTS_PER_NAME=1000 \
 *                AUTH__LOGIN_ATTEMPTS_PER_ADDRESS=1000 \
 *                AUTH__LOGIN_ATTEMPTS_PER_NAME_EVERYWHERE=1000 uv run uvicorn src.interface.api.app:app --port 8021
 *   2. Vite:     BROWSER=none VITE_API_TARGET=http://localhost:8021 pnpm --prefix web exec vite --port 5194
 *   3. Run:      E2E_BASE_URL=http://localhost:5194 E2E_API_URL=http://localhost:8021 \
 *                  pnpm --prefix web exec playwright test e2e/home.spec.ts
 * Set E2E_SHOTS to a folder to also save screenshots of each page, light and dark.
 *
 * Everything is seeded through the API: Alice and Bob, then the work. Each width seeds
 * its own items, named with the width, so the two runs never touch each other's.
 */

import {
  type APIRequestContext,
  type BrowserContext,
  expect,
  type Page,
  test,
} from "@playwright/test";
import {
  addItem,
  agentTool,
  DESKTOP,
  daysFromNow,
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
  shoot,
  signedIn,
  startDrag,
  toast,
  tokenSecret,
} from "./helpers";

const WHY = { why: "Seeded for the test" };
const RUN = Date.now().toString(36).slice(-4);
/** The agent's writes in one run: enough to fold into one line. */
const RUN_WRITES = 10;

/** The menu's Home pages, in order, by label and path. */
const PAGES = [
  ["Projects", "/home/projects"],
  ["Needs you", "/home/needs-you"],
  ["Tasks", "/home/tasks"],
  ["Decisions", "/home/decisions"],
  ["People and firms", "/home/people"],
  ["Places", "/home/places"],
  ["Inbox", "/home/captures"],
  ["Agent changes", "/home/review"],
] as const;

interface People {
  anon: APIRequestContext;
  alice: APIRequestContext;
  aliceId: string;
  bobId: string;
  syncSecret: string;
}

let people: People;

test.beforeAll(async () => {
  const anon = await setupCouple();
  const alice = await login("Alice");
  const aliceId = await personId(alice, "Alice");
  people = {
    anon,
    alice,
    aliceId,
    bobId: await personId(alice, "Bob"),
    syncSecret: await tokenSecret(alice, "sync"),
  };
});

// -- Fixtures: invented work for Alice and Bob --

interface Seeded {
  shed: string;
  t: (title: string) => string;
}

async function seed(tag: string): Promise<Seeded> {
  const { alice, aliceId, bobId } = people;
  const t = (title: string) => `${title} (${tag} ${RUN})`;
  // An agent of its own per width, so each width's writes are one run.
  const secret = await tokenSecret(alice, "agent-write", aliceId);
  const tool = <T>(name: string, args: Record<string, unknown>) =>
    agentTool<T>(people.anon, secret, name, args);
  const item = (data: Record<string, unknown>) =>
    addItem(alice, { ...WHY, ...data });
  // The agent's writes, one reason for all: one run, read as one line.
  const said = {
    why: t("From the builder's plan"),
    source: "the plan",
    dry_run: false,
  };
  const phase = await tool<{ phase: { id: string } }>("set_phase", {
    ...said,
    name: t("Groundwork"),
    position: 0,
  });
  const firm = await post<{ id: string }>(alice, "/home/parties", {
    ...WHY,
    name: t("Oak Fence Co"),
    kind: "firm",
  });
  const yard = await post<{ id: string }>(alice, "/home/places", {
    ...WHY,
    name: t("Back yard"),
  });
  const shed = await item({
    type: "project",
    title: t("Build the shed"),
    fields: {
      owner_person_id: aliceId,
      target: daysFromNow(90),
      phase_id: phase.phase.id,
    },
  });
  const garden = await item({
    type: "project",
    title: t("Plan the garden"),
    fields: { owner_person_id: aliceId },
  });
  const pad = await item({
    type: "task",
    title: t("Pour the pad"),
    parent_id: shed,
  });
  await post(alice, `/home/items/${pad}/places`, { ...WHY, place_id: yard.id });
  await item({ type: "task", title: t("Buy the screws"), parent_id: shed });
  // Alice asked the firm a month ago: hers to chase.
  await item({
    type: "task",
    title: t("Fence quote"),
    parent_id: shed,
    fields: { waiting_on_party_id: firm.id, asked_on: daysFromNow(-30) },
  });
  const roof = await item({
    type: "decision",
    title: t("Shed roof"),
    parent_id: shed,
    fields: { owner_person_id: aliceId, pick: "one" },
  });
  const metal = await item({
    type: "option",
    title: t("Metal roof"),
    parent_id: roof,
  });
  await item({ type: "option", title: t("Shingle roof"), parent_id: roof });
  await item({
    type: "task",
    title: t("Order metal sheets"),
    parent_id: metal,
  });

  for (const [person, text] of [
    [aliceId, t("Thought to file")],
    [aliceId, t("Thought to dismiss")],
    [bobId, t("Bob's thought")],
  ]) {
    await sendCapture(people.anon, people.syncSecret, person, text);
  }
  for (let i = 1; i <= RUN_WRITES; i++) {
    const title = t(`Plant bed ${i}`);
    await item({ type: "task", title, parent_id: garden });
    const found = await tool<{ items: { ref: string; title: string }[] }>(
      "search_items",
      { query: title },
    );
    await tool("update_item", {
      item: found.items.find((x) => x.title === title)?.ref,
      changes: { lead_time_days: i },
      ...said,
    });
  }
  return { shed, t };
}

const heading = (page: Page) => page.getByRole("heading", { level: 1 });
const panelHeading = (page: Page) =>
  recordPanel(page).getByRole("heading", { level: 2 });

/** Picks a list page's view by its tab's words. */
const view = (page: Page, label: string) =>
  page
    .getByRole("radiogroup", { name: "Views" })
    .getByText(new RegExp(`^${label}\\s*\\d*$`))
    .click();

/** The value of a record's field, by its label. */
const field = (page: Page, label: string) =>
  page
    .locator("main dt", { hasText: new RegExp(`^${label}$`) })
    .locator("xpath=following-sibling::dd[1]");

for (const vp of DESKTOP) {
  test.describe(`Home at ${vp.name} width`, () => {
    test.describe.configure({ mode: "serial" });
    let data: Seeded;
    let context: BrowserContext;
    let page: Page;
    let t: Seeded["t"];

    test.beforeAll(async ({ browser }) => {
      test.setTimeout(120_000);
      data = await seed(vp.name);
      t = data.t;
      context = await signedIn(browser, people.alice, vp);
      page = await context.newPage();
    });

    test.afterAll(async () => {
      await context.close();
    });

    test("Home opens on Projects, and the menu lists its eight pages with one figure", async () => {
      await page.goto("/settings");
      await page.goto("/home");
      await expect(page).toHaveURL(/\/home\/projects$/);
      // The redirect took the place of /home: Back returns to where Alice was.
      await page.goBack();
      await expect(page).toHaveURL(/\/settings$/);

      await page.goto("/home/needs-you");
      const menu = page.getByRole("navigation", { name: "App navigation" });
      await expect(menu.getByRole("link")).toHaveText([
        "Projects",
        /^Needs you\D*\d+$/,
        "Tasks",
        "Decisions",
        "People and firms",
        "Places",
        "Inbox",
        "Agent changes",
        "Settings",
      ]);
      // The one figure is what Needs you holds to do and to decide.
      const count = async (label: string) =>
        Number(
          (await groupHeader(page, label).textContent())?.match(/\d+$/)?.[0],
        );
      const figure = Number(
        (
          await menu.getByRole("link", { name: /^Needs you/ }).textContent()
        )?.match(/\d+$/)?.[0],
      );
      expect(figure).toBe((await count("To do")) + (await count("To decide")));

      for (const [label, path] of PAGES) {
        await menu.getByRole("link", { name: new RegExp(`^${label}`) }).click();
        await expect(page).toHaveURL(new RegExp(`${path}$`));
        await expect(heading(page)).toHaveText(label);
        await expect(page.getByRole("table", { name: label })).toBeVisible();
        await expect(
          menu.getByRole("link", { name: new RegExp(`^${label}`) }),
        ).toHaveAttribute("aria-current", "page");
        await shoot(page, path.slice(1).replaceAll("/", "-"), vp.name);
      }
    });

    test("Tasks: a view, search, a filter, Group, and a header sort", async () => {
      await page.goto("/home/tasks");
      const pad = homeRow(page, t("Pour the pad"));
      const quote = homeRow(page, t("Fence quote"));
      await expect(pad).toBeVisible();

      await view(page, "Waiting on others");
      await expect(page).toHaveURL(/view=waiting/);
      await expect(quote).toBeVisible();
      await expect(pad).toHaveCount(0);
      await view(page, "Open");
      await expect(pad).toBeVisible();

      const search = page.getByRole("textbox", { name: "Search tasks" });
      await search.fill(t("Pour the pad"));
      await expect(page).toHaveURL(/q=/);
      await expect(pad).toBeVisible();
      await expect(quote).toHaveCount(0);
      await search.fill("");
      await expect(quote).toBeVisible();

      await page.getByRole("button", { name: "Filter" }).click();
      const filter = page.getByRole("dialog", { name: "Filter" });
      await filter
        .getByRole("group", { name: "Status" })
        .getByRole("checkbox", { name: /^Waiting\b/ })
        .click();
      await page.keyboard.press("Escape");
      const chip = page.getByRole("button", {
        name: /^Remove Status: Waiting/,
      });
      await expect(chip).toBeVisible();
      await expect(quote).toBeVisible();
      await expect(pad).toHaveCount(0);
      await chip.click();
      await expect(pad).toBeVisible();

      await page.getByRole("button", { name: "Group" }).click();
      await page.getByRole("menuitemradio", { name: "Status" }).click();
      await expect(page).toHaveURL(/group=status/);
      await expect(groupHeader(page, "Waiting")).toBeVisible();

      await page.getByRole("button", { name: "Due", exact: true }).click();
      await expect(page.getByText("Sorted by Due ·")).toBeVisible();
      await page.getByRole("button", { name: "Back to order" }).click();
      await expect(page.getByText("Sorted by Due ·")).toHaveCount(0);
      // Back to order also takes the view's own grouping again.
      await expect(page).not.toHaveURL(/sort=|group=/);
      await expect(groupHeader(page, t("Build the shed"))).toBeVisible();
    });

    test("Tasks: a hidden column, comfortable rows and a fold survive a reload", async () => {
      await page.goto("/home/tasks");
      const shed = groupHeader(page, t("Build the shed"));
      const place = page.getByRole("columnheader", { name: /^Place/ });
      await expect(place).toBeVisible();

      await page.getByRole("button", { name: "Columns" }).click();
      const columns = page.getByRole("dialog", { name: "Columns" });
      await columns.getByRole("checkbox", { name: "Place" }).uncheck();
      await columns.getByText("Comfortable", { exact: true }).click();
      await page.keyboard.press("Escape");
      await shed.click();
      await expect(shed).toHaveAttribute("aria-expanded", "false");

      await page.reload();
      await expect(shed).toHaveAttribute("aria-expanded", "false");
      await expect(place).toHaveCount(0);
      const row = page.locator("tr[data-row-id]").first();
      expect((await row.boundingBox())?.height).toBe(44);

      // Reset brings the columns and rows back; the fold is the group's own.
      await page.getByRole("button", { name: /^Columns/ }).click();
      await page.getByRole("button", { name: "Reset" }).click();
      await page.keyboard.press("Escape");
      await expect(place).toBeVisible();
      await shed.click();
      await expect(shed).toHaveAttribute("aria-expanded", "true");
    });

    test("a row opens its record in the panel, at the record's own URL", async () => {
      const title = t("Fence quote");
      await page.goto("/home/tasks");
      await openRow(page, title);
      await expect(page).toHaveURL(/\/home\/tasks\/[\w-]+$/);
      const url = page.url();
      await shoot(page, "tasks-panel", vp.name);

      // A field's link opens its record in the panel; Back returns to the task.
      const firm = t("Oak Fence Co");
      await recordPanel(page).getByRole("link", { name: firm }).click();
      await expect(panelHeading(page)).toHaveText(firm);
      await expect(page).toHaveURL(/\/home\/people\/[\w-]+$/);
      await recordPanel(page)
        .getByRole("button", { name: `Back to ${title}` })
        .click();
      await expect(panelHeading(page)).toHaveText(title);
      expect(page.url()).toBe(url);

      // A reload keeps the panel over the list.
      await page.reload();
      await expect(panelHeading(page)).toHaveText(title);
      await expect(heading(page)).toHaveText("Tasks");

      // A press on the title edits it; with nothing typed Escape closes the panel, and
      // focus goes back to the row.
      await recordPanel(page)
        .getByRole("textbox", { name: `Rename: ${title}` })
        .click();
      await page.keyboard.press("Escape");
      await expect(recordPanel(page)).toHaveCount(0);
      await expect(page).toHaveURL(/\/home\/tasks$/);
      await expect(
        homeRow(page, title).locator("th[scope=row] a[href]"),
      ).toBeFocused();

      // Open page shows the record's own page at the same URL.
      await openRow(page, title);
      await recordPanel(page)
        .getByRole("link", { name: `Open page: ${title}` })
        .click();
      await expect(recordPanel(page)).toHaveCount(0);
      await expect(heading(page)).toHaveText(title);
      await expect(heading(page)).toBeFocused();
      await expect(
        page.getByRole("navigation", { name: "Breadcrumb" }),
      ).toHaveText(`Projects › ${t("Build the shed")}`);
      expect(page.url()).toBe(url);

      // The URL pasted into a new tab shows the same page.
      const pasted = await context.newPage();
      await pasted.goto(url);
      await expect(heading(pasted)).toHaveText(title);
      await pasted.close();
    });

    test("each kind's record opens as its own page", async () => {
      for (const [list, title] of [
        ["tasks", t("Pour the pad")],
        ["projects", t("Build the shed")],
        ["decisions", t("Shed roof")],
        ["people", t("Oak Fence Co")],
        ["places", t("Back yard")],
      ]) {
        await page.goto(`/home/${list}`);
        await openRow(page, title);
        if (list === "projects") {
          // A phase's page opens from a project's Phase.
          await recordPanel(page)
            .getByRole("link", { name: t("Groundwork") })
            .click();
          await expect(panelHeading(page)).toHaveText(t("Groundwork"));
          await recordPanel(page)
            .getByRole("link", { name: /^Open page/ })
            .click();
          await expect(page).toHaveURL(/\/home\/phases\/[\w-]+$/);
          await expect(heading(page)).toHaveText(t("Groundwork"));
          await shoot(page, "record-phase", vp.name);
          await page.goBack();
          await page.goto(`/home/${list}`);
          await openRow(page, title);
        }
        await recordPanel(page)
          .getByRole("link", { name: `Open page: ${title}` })
          .click();
        await expect(page).toHaveURL(new RegExp(`/home/${list}/[\\w-]+$`));
        await expect(heading(page)).toHaveText(title);
        await shoot(page, `record-${list}`, vp.name);
      }
    });

    test("a firm is renamed and given another kind where it is read, and both undo", async () => {
      await page.goto("/home/people");
      const firm = t("Oak Fence Co");
      const renamed = t("Oak Fencing, Inc.");
      await openRow(page, firm);
      const name = recordPanel(page).getByRole("textbox", {
        name: /^Rename: /,
      });
      await name.fill(renamed);
      await name.press("Enter");
      await expect(toast(page, `${renamed}: renamed`)).toBeVisible();
      await expect(homeRow(page, renamed)).toBeVisible();
      await name.press("ControlOrMeta+z");
      await expect(toast(page, `${firm}: undone`)).toBeVisible();
      await expect(homeRow(page, firm)).toBeVisible();

      await recordPanel(page)
        .getByRole("button", { name: `Change Kind: ${firm}` })
        .click();
      await page.getByRole("menuitemradio", { name: "Agency" }).click();
      await expect(toast(page, `${firm}: Agency`)).toBeVisible();
      await expect(field(page, "Kind")).toHaveText("Agency");
      await page.keyboard.press("ControlOrMeta+z");
      await expect(toast(page, `${firm}: undone`)).toBeVisible();
      await expect(field(page, "Kind")).toHaveText("Firm");
    });

    test("a task added in its row goes in its project, and its Undo drops it", async () => {
      await page.goto("/home/tasks");
      const added = t("Rent a saw");
      const group = page.locator("tbody", {
        has: groupHeader(page, t("Build the shed")),
      });
      const add = group.getByRole("textbox", { name: "Add task" });
      await add.fill(added);
      await add.press("Enter");
      await expect(toast(page, `${added}: added`)).toBeVisible();
      await expect(group).toContainText(added);
      await expect(add).toHaveValue("");
      await expect(add).toBeFocused();
      await add.press("ControlOrMeta+z");
      await expect(toast(page, `${added}: undone`)).toBeVisible();
      await expect(homeRow(page, added)).toHaveCount(0);
    });

    test("a moved date is not saved without a why", async () => {
      await page.goto("/home/tasks");
      const title = t("Pour the pad");
      await openRow(page, title);
      const due = field(page, "Due");
      const edit = recordPanel(page).getByRole("button", {
        name: `Change Due: ${title}`,
      });
      const layer = page.getByRole("dialog", { name: `Change Due: ${title}` });
      const day = layer.getByLabel("Due", { exact: true });
      const why = layer.getByLabel("Why (needed)");
      // A first date asks its source, and no why.
      await edit.click();
      await day.fill(daysFromNow(10));
      await page.keyboard.press("Enter");
      await expect(layer.getByLabel("Source")).toBeFocused();
      await expect(why).toHaveCount(0);
      await page.keyboard.type("the plan");
      await page.keyboard.press("Enter");
      await expect(due).toContainText("the plan");
      const before = await due.textContent();

      // Moved, it asks why; left with none, it stays, and a message says so.
      await edit.click();
      await day.fill(daysFromNow(20));
      await page.keyboard.press("Enter");
      await expect(why).toBeFocused();
      await heading(page).click();
      await expect(layer).toHaveCount(0);
      await expect(
        toast(page, `${title}: Due not saved: Why missing`),
      ).toBeVisible();
      await expect(due).toHaveText(before ?? "");

      await edit.click();
      await day.fill(daysFromNow(20));
      await why.fill("The concrete comes later");
      await page.keyboard.press("Enter");
      await expect(due).not.toHaveText(before ?? "");
      await expect(edit).toBeFocused();
      // The panel can show the new date before the toast offers its Undo.
      await expect(
        page.getByRole("button", { name: "Undo", exact: true }),
      ).toBeVisible();
      await page.keyboard.press("ControlOrMeta+z");
      await expect(toast(page, `${title}: undone`)).toBeVisible();
      await expect(due).toHaveText(before ?? "");
    });

    test("the browser's Back saves the notes being typed, with their Undo", async () => {
      await page.goto("/home/tasks");
      const title = t("Pour the pad");
      await openRow(page, title);
      const notes = recordPanel(page).getByRole("textbox", {
        name: `Change Notes: ${title}`,
      });
      await notes.click();
      await page.keyboard.type("Order the gravel first");
      await page.goBack();
      await expect(recordPanel(page)).toHaveCount(0);
      await expect(toast(page, `${title}: Notes saved`)).toBeVisible();
      await openRow(page, title);
      await expect(notes).toHaveValue("Order the gravel first");
      await page.keyboard.press("ControlOrMeta+z");
      await expect(toast(page, `${title}: undone`)).toBeVisible();
      await expect(notes).toHaveValue("");
    });

    test("a project's page lists its steps in order, with Done folded at the foot", async () => {
      await page.goto(`/home/projects/${data.shed}`);
      const steps = page.getByRole("table", { name: t("Build the shed") });
      const titles = steps.locator("tbody").first().locator("th[scope=row]");
      await expect(titles).toHaveText([
        t("Pour the pad"),
        t("Buy the screws"),
        t("Fence quote"),
        t("Shed roof"),
      ]);
      const screws = t("Buy the screws");
      await steps.getByRole("button", { name: `Mark done: ${screws}` }).click();
      await expect(toast(page, `${screws}: done`)).toBeVisible();
      // The done step holds its place until Sort again; then it sits in Done, folded.
      await expect(titles.nth(1)).toHaveText(screws);
      await page.getByRole("button", { name: "Sort again" }).click();
      const done = groupHeader(page, "Done");
      await expect(done).toHaveAttribute("aria-expanded", "false");
      await expect(steps.locator("tbody").last()).toContainText("Done");
      await expect(homeRow(page, screws)).toHaveCount(0);
      await done.click();
      await expect(homeRow(page, screws)).toBeVisible();
    });

    test("a dragged project and step keep their place after a reload, and an agent reads the same order", async () => {
      const { alice, aliceId, anon } = people;
      const item = (title: string, parent_id?: string) =>
        addItem(alice, {
          ...WHY,
          type: parent_id ? "task" : "project",
          title: t(title),
          parent_id,
          fields: parent_id
            ? undefined
            : { owner_person_id: aliceId, priority: "must" },
        });
      const first = await item("Queue first");
      await item("Queue second");
      for (const n of [1, 2, 3]) await item(`Queue step ${n}`, first);
      await page.goto("/home/projects");
      const row = (title: string) => homeRow(page, t(title));
      await page
        .getByRole("button", { name: `Steps: ${t("Queue first")}` })
        .click();
      await expect(row("Queue step 3")).toBeVisible();
      await row("Queue step 2").evaluate((el) =>
        el.scrollIntoView({ block: "center" }),
      );
      const shown = async () =>
        (await rowTitles(page)).filter(
          (title) => title?.startsWith("Queue") && title.includes(vp.name),
        );

      await startDrag(page, row("Queue step 3"));
      await moveOver(page, row("Queue step 1"), "upper");
      await page.mouse.up();
      await expect(toast(page, `${t("Queue step 3")}: moved`)).toBeVisible();
      await startDrag(page, row("Queue second"));
      await moveOver(page, row("Queue first"), "upper");
      await page.mouse.up();
      await expect(toast(page, `${t("Queue second")}: moved`)).toBeVisible();

      const order = [
        "Queue second",
        "Queue first",
        "Queue step 3",
        "Queue step 1",
        "Queue step 2",
      ].map(t);
      await expect.poll(shown).toEqual(order);
      await page.reload();
      await expect.poll(shown).toEqual(order);

      const secret = await tokenSecret(alice, "agent-write", aliceId);
      const read = await agentTool<{ items: { title: string }[] }>(
        anon,
        secret,
        "search_items",
        { query: "Queue" },
      );
      expect(
        read.items.map((i) => i.title).filter((x) => x.includes(vp.name)),
      ).toEqual(order);
    });

    test("a decision chosen reads Decided", async () => {
      const roof = t("Shed roof");
      await page.goto("/home/decisions");
      await openRow(page, roof);
      await recordPanel(page)
        .getByRole("link", { name: `Open page: ${roof}` })
        .click();
      const choose = page.getByRole("button", { name: "Choose", exact: true });
      await expect(choose).toBeDisabled();
      await page.getByRole("radio", { name: t("Metal roof") }).check();
      await choose.click();
      const dialog = page.getByRole("dialog");
      await dialog.getByLabel(/^Why/).fill("Lasts longer");
      await dialog.getByRole("button", { name: "Record the choice" }).click();
      await expect(dialog).toBeHidden();
      await expect(page.locator("main")).toContainText("Decided");
      await expect(choose).toHaveCount(0);
    });

    test("Inbox: File, Dismiss with its reason, and Undo", async () => {
      await page.goto("/home/captures");
      // Alice's captures show; Bob's group is folded under its count.
      await expect(groupHeader(page, "Alice")).toHaveAttribute(
        "aria-expanded",
        "true",
      );
      await expect(groupHeader(page, "Bob")).toHaveAttribute(
        "aria-expanded",
        "false",
      );

      const filed = t("Thought to file");
      await page.getByRole("button", { name: `File: ${filed}` }).click();
      const file = page.getByRole("dialog");
      await file
        .getByLabel("Project")
        .selectOption({ label: t("Build the shed") });
      await file.getByRole("button", { name: "File", exact: true }).click();
      await expect(toast(page, `${filed}: filed`)).toBeVisible();
      await expect(homeRow(page, filed)).toHaveCount(0);

      const dismissed = t("Thought to dismiss");
      await page.getByRole("button", { name: `Dismiss: ${dismissed}` }).click();
      const dismiss = page.getByRole("dialog");
      const save = dismiss.getByRole("button", {
        name: "Dismiss",
        exact: true,
      });
      await expect(save).toBeDisabled();
      await dismiss.getByLabel(/^Reason/).fill("Already done");
      await save.click();
      await expect(toast(page, `${dismissed}: dismissed`)).toBeVisible();
      await expect(homeRow(page, dismissed)).toHaveCount(0);

      // Undo on the filed capture puts it back to file.
      await view(page, "Filed");
      await page.getByRole("button", { name: `Undo: ${filed}` }).click();
      await expect(homeRow(page, filed)).toHaveCount(0);
      await view(page, "To file");
      await expect(homeRow(page, filed)).toBeVisible();
    });

    test("a run on Needs you opens its group on Agent changes", async () => {
      await page.goto("/home/needs-you");
      const why = t("From the builder's plan");
      await homeRow(page, why).getByRole("link", { name: why }).click();
      await expect(page).toHaveURL(/\/home\/review$/);
      const run = groupHeader(page, why);
      await expect(run).toHaveAttribute("aria-expanded", "true");
      await expect(run).toBeInViewport();
    });
  });
}
