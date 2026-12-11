/**
 * The Work pages end to end, at phone width and laptop width, against a running app.
 *
 * Needs, on a fresh database with the tracker open (`TRACKER__OPEN=true`):
 *   1. The API:  uv run uvicorn src.interface.api.app:app --port 8021
 *   2. Vite:     VITE_API_TARGET=http://localhost:8021 pnpm --prefix web exec vite --port 5194
 *   3. Run:      E2E_BASE_URL=http://localhost:5194 E2E_API_URL=http://localhost:8021 \
 *                  pnpm --prefix web exec playwright test e2e/work.spec.ts
 * Set E2E_SHOTS to a folder to also save screenshots of each page, light and dark.
 *
 * Everything is seeded through the API: Alice and Bob, then the work. Each width seeds
 * its own items, named with the width, so the two runs never touch each other's.
 */

import { join } from "node:path";
import {
  type APIRequestContext,
  type Browser,
  type BrowserContext,
  expect,
  type Page,
  request,
  test,
} from "@playwright/test";

const API = process.env.E2E_API_URL ?? "http://localhost:8021";
const SHOTS = process.env.E2E_SHOTS;
const PASSWORD = "password";
const MCP_VERSION = "2026-07-28";

const VIEWPORTS = [
  { name: "phone", width: 390, height: 844 },
  { name: "laptop", width: 1280, height: 800 },
] as const;

const NO_REF = /\bW-\d+/;

function daysFromNow(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

// -- The API, as Alice, Bob, and an agent --

interface People {
  alice: APIRequestContext;
  bob: APIRequestContext;
  aliceId: string;
  bobId: string;
  agent: APIRequestContext;
  secret: string;
}

let people: People;

async function login(name: string): Promise<APIRequestContext> {
  const api = await request.newContext({ baseURL: API });
  const res = await api.post("/api/v1/auth/login", {
    data: { name, password: PASSWORD },
  });
  expect(res.status(), await res.text()).toBe(200);
  return api;
}

async function post<T = string>(
  api: APIRequestContext,
  path: string,
  data: unknown,
): Promise<T> {
  const res = await api.post(`/api/v1${path}`, { data });
  expect(res.ok(), await res.text()).toBe(true);
  return res.json();
}

/** One MCP tool call as the agent, as `tests/integration/work/test_agent_face.py` does. */
async function tool(
  name: string,
  args: Record<string, unknown>,
): Promise<Record<string, unknown>> {
  const res = await people.agent.post("/mcp", {
    headers: {
      Authorization: `Bearer ${people.secret}`,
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

/** The agent's handle for an item, found by its title; it stays out of every page. */
async function agentRef(title: string): Promise<string> {
  const found = (await tool("search_work", { query: title })) as {
    items: { ref: string; title: string }[];
  };
  const item = found.items.find((i) => i.title === title);
  expect(item, `the agent finds ${title}`).toBeTruthy();
  return (item as { ref: string }).ref;
}

test.beforeAll(async () => {
  const anon = await request.newContext({ baseURL: API });
  // A rerun finds the couple already set up; logging in is all it needs.
  await anon.post("/api/v1/persons/setup", {
    data: {
      name1: "Alice",
      name2: "Bob",
      password1: PASSWORD,
      password2: PASSWORD,
    },
  });
  const alice = await login("Alice");
  const bob = await login("Bob");
  const persons = (await (await alice.get("/api/v1/persons/")).json()) as {
    id: string;
    name: string;
  }[];
  const aliceId = persons.find((p) => p.name === "Alice")?.id as string;
  const bobId = persons.find((p) => p.name === "Bob")?.id as string;
  // A name per setup: each worker (and a rerun) makes its own token.
  const issued = await post<{ secret: string }>(alice, "/tokens", {
    name: `checker-${Date.now()}-${Math.floor(Math.random() * 1e6)}`,
    role: "agent:checker",
    scopes: ["tracker:read", "tracker:write"],
    for_person_id: aliceId,
  });
  people = { alice, bob, aliceId, bobId, agent: anon, secret: issued.secret };
});

// -- Fixtures: invented work for Alice and Bob --

interface Seeded {
  shed: string;
  fence: string;
  pad: string;
  decision: string;
  t: (title: string) => string;
}

async function seed(tag: string): Promise<Seeded> {
  const { alice, aliceId, bobId } = people;
  const t = (title: string) => `${title} (${tag})`;
  const item = (data: Record<string, unknown>) =>
    post(alice, "/work/items", { why: "Seeded for the test", ...data });
  const firm = await post<{ id: string }>(alice, "/work/parties", {
    name: t("Oak Fence Co"),
    kind: "firm",
    why: "Seeded for the test",
  });
  await post(alice, "/work/places", {
    name: t("Back yard"),
    why: "Seeded for the test",
  });
  const shed = await item({
    type: "project",
    title: t("Build the shed"),
    fields: { owner_person_id: aliceId, target: daysFromNow(90) },
  });
  const fence = await item({
    type: "project",
    title: t("Fix the fence"),
    fields: { owner_person_id: bobId },
  });
  const pad = await item({
    type: "task",
    title: t("Pour the pad"),
    parent_id: shed,
  });
  await alice.put(`/api/v1/work/items/${pad}/dates/finish`, {
    data: {
      value: daysFromNow(10),
      source: "the plan",
      why: "Seeded for the test",
    },
  });
  const decision = await item({
    type: "decision",
    title: t("Shed roof"),
    parent_id: shed,
    fields: { owner_person_id: aliceId, pick: "one" },
  });
  const metal = await item({
    type: "option",
    title: t("Metal roof"),
    parent_id: decision,
  });
  const shingle = await item({
    type: "option",
    title: t("Shingle roof"),
    parent_id: decision,
  });
  await item({
    type: "task",
    title: t("Order metal sheets"),
    parent_id: metal,
  });
  await item({ type: "task", title: t("Order shingles"), parent_id: shingle });
  await item({
    type: "task",
    title: t("Fence quote"),
    parent_id: fence,
    fields: { waiting_on_party_id: firm.id, asked_on: daysFromNow(-30) },
  });
  await item({
    type: "task",
    title: t("Permit filing"),
    parent_id: shed,
    fields: {
      firm_due: daysFromNow(40),
      firm_due_set_by_party_id: firm.id,
      miss_cost: "Apply again",
    },
  });
  await post(alice, "/work/priority-lists", {
    steps: [
      { text: t("Get the shed going"), item_ids: [shed] },
      { text: t("Chase the fence"), item_ids: [fence] },
    ],
  });
  return { shed, fence, pad, decision, t };
}

async function signedIn(
  browser: Browser,
  as: APIRequestContext,
  viewport: {
    width: number;
    height: number;
  },
): Promise<BrowserContext> {
  return browser.newContext({
    storageState: await as.storageState(),
    viewport,
  });
}

async function noRef(page: Page) {
  await expect(page.locator("main")).not.toContainText(NO_REF);
}

function section(page: Page, name: string) {
  return page.getByRole("region", { name });
}

/** Each page scrolls inside `main`; let it grow so a full-page shot holds it all. */
const UNSCROLL =
  "main{overflow:visible!important}.h-screen{height:auto!important;overflow:visible!important}";

async function shoot(page: Page, name: string, width: string) {
  if (!SHOTS) return;
  const style = await page.addStyleTag({ content: UNSCROLL });
  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    await page.waitForTimeout(150);
    await page.screenshot({
      path: join(SHOTS, `${name}-${width}-${scheme}.png`),
      fullPage: true,
    });
  }
  await page.emulateMedia({ colorScheme: "light" });
  await style.evaluate((el) => el.remove());
}

for (const vp of VIEWPORTS) {
  test.describe(`Work at ${vp.name} width`, () => {
    test.describe.configure({ mode: "serial" });
    let data: Seeded;
    let context: BrowserContext;
    let page: Page;
    const size = { width: vp.width, height: vp.height };

    test.beforeAll(async ({ browser }) => {
      data = await seed(vp.name);
      context = await signedIn(browser, people.alice, size);
      page = await context.newPage();
    });

    test.afterAll(async () => {
      await context.close();
    });

    test("the first view shows each section, and no ref", async () => {
      await page.goto("/work");
      for (const name of [
        "Priorities",
        "Decisions due",
        "Yours to do",
        "Waiting on someone",
        "Firm dues",
      ]) {
        await expect(section(page, name)).toBeVisible();
      }
      await expect(section(page, "Priorities")).toContainText(
        data.t("Get the shed going"),
      );
      await expect(section(page, "Decisions due")).toContainText(
        data.t("Shed roof"),
      );
      await expect(section(page, "Yours to do")).toContainText(
        data.t("Pour the pad"),
      );
      const waiting = section(page, "Waiting on someone");
      await expect(waiting).toContainText(data.t("Fence quote"));
      // Each status names who set it and when; a stale one says so in words.
      await expect(waiting).toContainText("Alice ·");
      await expect(waiting).toContainText(
        "May be out of date: waiting longer than expected",
      );
      await expect(section(page, "Firm dues")).toContainText("Apply again");
      await noRef(page);
      await shoot(page, "work", vp.name);

      // Work is in the navigation while the tracker is open.
      if (vp.name === "phone") {
        await page.getByRole("button", { name: "More" }).click();
        await expect(page.getByRole("link", { name: "Work" })).toBeVisible();
        await page.keyboard.press("Escape");
      } else {
        await expect(
          page
            .getByRole("navigation", { name: "App navigation" })
            .getByRole("link", {
              name: "Work",
            }),
        ).toBeVisible();
      }
    });

    test("a new priority list replaces the shown one", async () => {
      await page.goto("/work");
      await page.getByRole("button", { name: "Write a new list" }).click();
      const dialog = page.getByRole("dialog");
      await page.getByRole("button", { name: "Remove step 2" }).click();
      await page
        .getByLabel("Step 1", { exact: true })
        .fill(data.t("Paint the porch"));
      await shoot(page, "priority-form", vp.name);
      await dialog.getByRole("button", { name: "Save the list" }).click();
      const priorities = section(page, "Priorities");
      await expect(priorities).toContainText(data.t("Paint the porch"));
      await expect(priorities).not.toContainText(data.t("Get the shed going"));
      await expect(priorities).toContainText("Alice");
      await noRef(page);
    });

    test("choosing an option turns on its work and drops the others", async () => {
      await page.goto(`/work/decisions/${data.decision}`);
      await expect(
        page.getByRole("heading", { name: data.t("Shed roof") }),
      ).toBeVisible();
      await shoot(page, "decision", vp.name);
      await page.getByRole("radio", { name: data.t("Metal roof") }).check();
      await page.getByLabel(/^Why/).fill(data.t("Lasts longer"));
      await page.getByRole("button", { name: "Record the choice" }).click();

      const options = section(page, "Options");
      const metal = options
        .getByRole("listitem")
        .filter({ hasText: data.t("Metal roof") })
        .first();
      const shingle = options
        .getByRole("listitem")
        .filter({ hasText: data.t("Shingle roof") })
        .first();
      await expect(metal).toContainText("Decided");
      await expect(shingle).toContainText("Dropped");
      await expect(
        page.getByRole("list", { name: `Work for ${data.t("Metal roof")}` }),
      ).toContainText("Ready");
      await expect(
        page.getByRole("list", { name: `Work for ${data.t("Shingle roof")}` }),
      ).toContainText("Dropped");

      const history = section(page, "History");
      await expect(history).toContainText("Alice");
      await expect(history).toContainText(data.t("Lasts longer"));
      await expect(history).toContainText("Status: Open → Final");
      await noRef(page);
    });

    test("a date move cannot be saved without a why", async () => {
      await page.goto(`/work/projects/${data.shed}`);
      await expect(
        page.getByRole("heading", { name: data.t("Build the shed") }),
      ).toBeVisible();
      await shoot(page, "project", vp.name);
      await page
        .getByRole("button", { name: `Dates: ${data.t("Pour the pad")}` })
        .click();
      const dialog = page.getByRole("dialog");
      await dialog.getByLabel("Date", { exact: true }).fill(daysFromNow(20));
      await dialog.getByLabel(/^Source/).fill("a call with the builder");
      const save = dialog.getByRole("button", { name: "Save the date" });
      await expect(save).toBeDisabled();
      await shoot(page, "date-form", vp.name);
      await dialog.getByLabel(/^Why/).fill("The concrete comes later");
      await expect(save).toBeEnabled();
      await save.click();
      await expect(section(page, "Items")).toContainText(
        "(a call with the builder)",
      );

      // The item form treats a target change as a date move, too.
      await page
        .getByRole("button", { name: `Change: ${data.t("Pour the pad")}` })
        .click();
      const form = page.getByRole("dialog");
      await form.getByRole("button", { name: "More fields" }).click();
      await form.getByLabel("Target").fill(daysFromNow(30));
      const saveItem = form.getByRole("button", { name: "Save changes" });
      await expect(saveItem).toBeDisabled();
      await expect(
        form.getByText("Why (needed for a date move)"),
      ).toBeVisible();

      // A refusal shows its reason in plain words.
      await form.getByLabel("Target").fill("");
      await form.getByLabel("Firm due", { exact: true }).fill(daysFromNow(15));
      await form.getByLabel(/^Why/).fill("The council set it");
      await saveItem.click();
      await expect(form.getByRole("alert")).toHaveText(
        "A firm due names who set it and what a miss costs",
      );
      await form.getByRole("button", { name: "Cancel" }).click();
      await noRef(page);
    });

    test("held changes settle and agent changes undo", async () => {
      test.setTimeout(60_000);
      const padTitle = data.t("Pour the pad");
      const ref = await agentRef(padTitle);
      // A title change is held for Alice; a status change applies at once.
      await tool("update_work_item", {
        item: ref,
        changes: { title: data.t("Level the pad") },
        why: data.t("Renamed in the builder's mail"),
        source: "builder's mail",
        dry_run: false,
      });
      await tool("update_work_item", {
        item: ref,
        changes: { status: "on_hold" },
        why: data.t("Rain all week"),
        source: "weather text",
        dry_run: false,
      });
      // A write from a stale read is held with both values.
      await tool("update_work_item", {
        item: ref,
        changes: { status: "done" },
        expect: { status: "open" },
        why: data.t("Photo of the pad"),
        source: "photo",
        dry_run: false,
      });

      await page.goto("/work");
      await page.getByRole("link", { name: /held for you/ }).click();
      await expect(page).toHaveURL(/\/work\/review$/);
      const held = section(page, "Held for you");
      await expect(held).toContainText(
        `Title: ${padTitle} → ${data.t("Level the pad")}`,
      );
      await expect(held).toContainText("checker");
      await expect(held).toContainText("builder's mail");
      const stale = held
        .getByRole("listitem")
        .filter({ hasText: data.t("Photo of the pad") });
      await expect(stale).toContainText(
        "The agent read Open; it is now On hold.",
      );
      await shoot(page, "review", vp.name);
      await noRef(page);

      await held
        .getByRole("listitem")
        .filter({ hasText: data.t("Renamed in the builder's mail") })
        .getByRole("button", { name: "Apply" })
        .click();
      await expect(held).not.toContainText(
        data.t("Renamed in the builder's mail"),
      );
      await stale.getByRole("button", { name: "Refuse" }).click();
      await expect(held).toContainText("Nothing is held for you.");

      // Undo puts back the value the agent replaced.
      const agent = section(page, "Agent changes on your items");
      const paused = agent
        .getByRole("listitem")
        .filter({ hasText: data.t("Rain all week") });
      await expect(paused).toContainText("Status: Open → On hold");
      await expect(paused).toContainText("weather text");
      await paused.getByRole("button", { name: "Undo" }).click();
      await expect(agent).not.toContainText(data.t("Rain all week"));

      // Someone changed the field since: Undo writes nothing and shows both values.
      await tool("update_work_item", {
        item: ref,
        changes: { lead_time_days: 3 },
        why: data.t("Supplier lead time"),
        source: "quote",
        dry_run: false,
      });
      await people.alice.patch(`/api/v1/work/items/${data.pad}`, {
        data: { changes: { lead_time_days: 9 }, why: "Phoned the supplier" },
      });
      const lead = agent
        .getByRole("listitem")
        .filter({ hasText: data.t("Supplier lead time") });
      await lead.getByRole("button", { name: "Undo" }).click();
      await expect(lead).toContainText("The agent set 3; it is now 9.");

      // The settled change is in the item's history with the settler.
      await page.goto(`/work/projects/${data.shed}`);
      await expect(section(page, "Items")).toContainText(
        data.t("Level the pad"),
      );
      const tracker = await (
        await people.alice.get("/api/v1/work/tracker")
      ).json();
      const pad = tracker.items.find((i: { id: string }) => i.id === data.pad);
      expect(pad.title).toBe(data.t("Level the pad"));
      const history = await (
        await people.alice.get(`/api/v1/work/records/${data.pad}/history`)
      ).json();
      const settled = history.find(
        (c: { field: string; new_value: string; state: string }) =>
          c.field === "title" && c.state === "settled",
      );
      expect(settled.settled_by_person_id).toBe(people.aliceId);
      expect(settled.settled_outcome).toBe("applied");
    });

    test("Bob's change and an agent's change reach Alice's open page", async ({
      browser,
    }) => {
      await page.goto("/work");
      const firm = section(page, "Firm dues");
      await expect(firm).toContainText(data.t("Permit filing"));

      // Bob renames a task on his own page; Alice's page shows it without a reload.
      const bob = await signedIn(browser, people.bob, size);
      const bobPage = await bob.newPage();
      await bobPage.goto(`/work/projects/${data.shed}`);
      await bobPage
        .getByRole("button", { name: `Change: ${data.t("Permit filing")}` })
        .click();
      const dialog = bobPage.getByRole("dialog");
      await dialog.getByLabel("Title").fill(data.t("File the permit"));
      await dialog.getByRole("button", { name: "Save changes" }).click();
      await expect(dialog).toBeHidden();
      await bob.close();
      await expect(firm).toContainText(data.t("File the permit"));

      // An agent puts a wait on hold; the line's state changes on Alice's page.
      const quote = section(page, "Waiting on someone")
        .getByRole("listitem")
        .filter({ hasText: data.t("Fence quote") });
      await expect(quote).toContainText("Waiting");
      await tool("update_work_item", {
        item: await agentRef(data.t("Fence quote")),
        changes: { status: "on_hold" },
        why: "The firm is closed for the holidays",
        source: "firm's auto-reply",
        dry_run: false,
      });
      await expect(quote).toContainText("On hold");
      await expect(quote).toContainText(/checker[^·]* · firm's auto-reply · /);
    });

    test("parties and places pages", async () => {
      await page.goto("/work/records");
      await expect(section(page, "Parties")).toContainText(
        data.t("Oak Fence Co"),
      );
      await expect(section(page, "Places")).toContainText(data.t("Back yard"));
      await page.getByRole("button", { name: "Add a place" }).click();
      const dialog = page.getByRole("dialog");
      await dialog
        .getByLabel("Name", { exact: true })
        .fill(data.t("Front porch"));
      await dialog.getByRole("button", { name: "Add the place" }).click();
      await expect(section(page, "Places")).toContainText(
        data.t("Front porch"),
      );
      await shoot(page, "records", vp.name);
      await noRef(page);

      // An item can be put at the new place, and its project page says so.
      await page.goto(`/work/projects/${data.shed}`);
      await page
        .getByRole("button", {
          name: `Blockers and places: ${data.t("Order metal sheets")}`,
        })
        .click();
      const links = page.getByRole("dialog");
      await links
        .getByLabel("Add a place")
        .selectOption({ label: data.t("Front porch") });
      await links.getByRole("button", { name: "Add" }).nth(1).click();
      await expect(links).toContainText(data.t("Front porch"));
      await links.getByRole("button", { name: "Done" }).click();
      await expect(section(page, "Items")).toContainText(
        `At ${data.t("Front porch")}`,
      );
    });
  });
}
