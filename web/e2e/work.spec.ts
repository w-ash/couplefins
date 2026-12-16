/**
 * The Work pages end to end, at phone width and laptop width, against a running app.
 *
 * Needs, on a fresh database:
 *   1. The API:  AUTH__LOGIN_ATTEMPTS_PER_NAME=1000 \
 *                AUTH__LOGIN_ATTEMPTS_PER_ADDRESS=1000 \
 *                AUTH__LOGIN_ATTEMPTS_PER_NAME_EVERYWHERE=1000 uv run uvicorn src.interface.api.app:app --port 8021
 *   2. Vite:     VITE_API_TARGET=http://localhost:8021 pnpm --prefix web exec vite --port 5194
 *   3. Run:      E2E_BASE_URL=http://localhost:5194 E2E_API_URL=http://localhost:8021 \
 *                  pnpm --prefix web exec playwright test e2e/work.spec.ts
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
  daysFromNow,
  escapeRegExp,
  login,
  PASSWORD,
  personId,
  post,
  section,
  setupCouple,
  shoot,
  signedIn,
  VIEWPORTS,
} from "./helpers";

const MCP_VERSION = "2026-07-28";

const NO_REF = /\bW-\d+/;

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
  const anon = await setupCouple();
  const alice = await login("Alice");
  const bob = await login("Bob");
  const aliceId = await personId(alice, "Alice");
  const bobId = await personId(alice, "Bob");
  // A name per setup: each worker (and a rerun) makes its own token.
  const issued = await post<{ secret: string }>(alice, "/tokens", {
    current_password: PASSWORD,
    name: `checker-${Date.now()}-${Math.floor(Math.random() * 1e6)}`,
    role: "agent-write",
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
  await item({ type: "task", title: t("Buy the screws"), parent_id: shed });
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

async function noRef(page: Page) {
  await expect(page.locator("main")).not.toContainText(NO_REF);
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

    test("the first view leads with what needs Alice, and no ref", async () => {
      await page.goto("/work");
      const needs = section(page, "Needs you");
      await expect(needs).toContainText(data.t("Pour the pad"));
      // The other width's run shares the tracker, so this width's lines may sit past the fold.
      const more = needs.getByRole("button", { name: /^Show \d+ more$/ });
      if (await more.count()) await more.click();
      // Ready work with no date needs no one: it shows under its project.
      await expect(needs).not.toContainText(data.t("Buy the screws"));
      await expect(needs).not.toContainText("Ready");
      // Alice asked for the quote a month ago: the ask is hers to chase, named with
      // whom.
      await expect(needs).toContainText(data.t("Fence quote"));
      await expect(needs).toContainText(
        `Waits on ${data.t("Oak Fence Co")}, asked`,
      );
      await expect(needs).toContainText("No answer yet: ask again?");
      await expect(section(page, "To decide")).toContainText("Ours to decide");
      const projects = section(page, "Projects");
      await expect(projects).toContainText(data.t("Get the shed going"));
      await expect(projects).toContainText(data.t("Build the shed"));
      // No task done yet: no bar, and no "0 of n".
      await expect(projects).not.toContainText(/\b0 of \d+ tasks? done/);
      await expect(
        projects.getByRole("button", { name: "Add a project" }),
      ).toBeVisible();
      await expect(section(page, "Firm dues")).toContainText("Apply again");
      await noRef(page);
      await shoot(page, "work", vp.name);

      // Done in one tap, then Undo brings the task back.
      const pad = data.t("Pour the pad");
      await needs.getByRole("button", { name: `Done: ${pad}` }).click();
      const notice = page.getByRole("status").filter({ hasText: pad });
      await expect(notice).toContainText(`Marked done: ${pad}.`);
      await expect(needs).not.toContainText(pad);
      await notice.getByRole("button", { name: "Undo" }).click();
      await expect(notice).toContainText(`${pad} is open again.`);
      await expect(needs).toContainText(pad);

      // Work is in the navigation.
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
      const projects = section(page, "Projects");
      await expect(projects).toContainText(data.t("Paint the porch"));
      await expect(projects).not.toContainText(data.t("Get the shed going"));
      await expect(
        page.getByText(/^Projects follow Alice's priority list/),
      ).toBeVisible();
      await noRef(page);
    });

    test("choosing an option turns on its work and drops the others", async () => {
      await page.goto(`/work/decisions/${data.decision}`);
      await expect(
        page.getByRole("heading", { name: data.t("Shed roof") }),
      ).toBeVisible();
      await shoot(page, "decision", vp.name);
      await page.getByRole("radio", { name: data.t("Metal roof") }).check();
      await page.getByRole("button", { name: "Record a choice" }).click();
      const choice = page.getByRole("dialog");
      await choice.getByLabel(/^Why/).fill(data.t("Lasts longer"));
      await choice.getByRole("button", { name: "Record the choice" }).click();
      await expect(choice).toBeHidden();
      await expect(
        page.getByText(`Chose ${data.t("Metal roof")}`),
      ).toBeVisible();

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
      await history
        .getByRole("button", { name: "What changed, and why" })
        .click();
      await expect(history).toContainText("Alice");
      await expect(history).toContainText(data.t("Lasts longer"));
      await expect(history).toContainText("Decided");
      await noRef(page);
    });

    test("a date move cannot be saved without a why", async () => {
      await page.goto(`/work/projects/${data.shed}`);
      await expect(
        page.getByRole("heading", { name: data.t("Build the shed") }),
      ).toBeVisible();
      await shoot(page, "project", vp.name);
      // A task opens in place to its facts and its row actions.
      await page
        .getByRole("button", { name: data.t("Pour the pad"), exact: true })
        .click();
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
      await expect(page.locator("main")).toContainText(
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
      await expect(form.getByText("Why (needed)")).toBeVisible();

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

    test("agent changes apply at once and undo", async () => {
      test.setTimeout(60_000);
      const padTitle = data.t("Pour the pad");
      const ref = await agentRef(padTitle);
      // A title change and a status change both apply at once.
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

      await page.goto("/work");
      await page
        .getByRole("link", { name: /agent changes? on your items/i })
        .click();
      await expect(page).toHaveURL(/\/work\/review$/);
      await expect(page.getByText("Held for you")).toHaveCount(0);
      const agent = section(page, "Agent changes on your items");
      const renamed = agent
        .getByRole("listitem")
        .filter({ hasText: data.t("Renamed in the builder's mail") });
      await expect(renamed).toContainText(
        `Title: ${padTitle} → ${data.t("Level the pad")}`,
      );
      await expect(renamed).toContainText("checker");
      await expect(renamed).toContainText("builder's mail");
      await shoot(page, "review", vp.name);
      await noRef(page);

      // Undo puts back the value the agent replaced.
      const paused = agent
        .getByRole("listitem")
        .filter({ hasText: data.t("Rain all week") });
      await expect(paused).toContainText("Status: Open → On hold");
      await expect(paused).toContainText("weather text");
      await paused.getByRole("button", { name: "Undo" }).click();
      await expect(agent).not.toContainText(data.t("Rain all week"));

      // Someone changed the field since: no Undo, and the page shows both values.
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
      await expect(lead).toContainText("The agent set 3; it is now 9.");
      await expect(lead.getByRole("button", { name: "Undo" })).toHaveCount(0);

      // The agent's title change is in the item's history, applied.
      await page.goto(`/work/projects/${data.shed}`);
      await expect(page.locator("main")).toContainText(data.t("Level the pad"));
      const tracker = await (
        await people.alice.get("/api/v1/work/tracker")
      ).json();
      const pad = tracker.items.find((i: { id: string }) => i.id === data.pad);
      expect(pad.title).toBe(data.t("Level the pad"));
      expect(pad.status).toBe("open");
      const history = await (
        await people.alice.get(`/api/v1/work/records/${data.pad}/history`)
      ).json();
      const renamedChange = history.entries
        .flatMap((e: { changes: unknown[] }) => e.changes)
        .find(
          (c: { field: string; actor_kind: string }) =>
            c.field === "title" && c.actor_kind === "agent",
        );
      expect(renamedChange.state).toBe("applied");
    });

    test("a dropped task is one line, with its reason and history behind taps", async () => {
      const title = data.t("Answer about the visit");
      const id = await post(people.alice, "/work/items", {
        type: "task",
        title,
        parent_id: data.shed,
        why: "The builder asked",
      });
      const ref = await agentRef(title);
      const said = {
        item: ref,
        source: "builder's mail",
        agent_label: "helper",
        dry_run: false,
      };
      await tool("add_work_blocker", {
        ...said,
        blocker: await agentRef(data.t("Buy the screws")),
        why: "The screws come first",
      });
      await tool("update_work_item", {
        ...said,
        changes: { status: "dropped" },
        why: "Alice asked to remove it",
      });

      await page.goto(`/work/projects/${data.shed}`);
      const done = page.locator("section", {
        has: page.locator("#work-settled"),
      });
      await done.getByRole("button", { name: /^Show \d+$/ }).click();
      const row = page.locator(`#item-${id}`);
      await expect(row).toHaveText(
        new RegExp(`^${escapeRegExp(title)}Dropped \\w+ \\d+$`),
      );
      await row.getByRole("button", { name: title, exact: true }).click();
      await expect(row).toContainText("Alice asked to remove it");
      await expect(row).not.toContainText("checker");
      await expect(
        row.getByRole("button", { name: `Dates: ${title}` }),
      ).toHaveCount(0);
      await row.getByRole("button", { name: "History" }).click();
      await expect(row).toContainText("Alice's agent · from builder's mail");
      await expect(row).toContainText(
        `Now comes after ${data.t("Buy the screws")}`,
      );
      await expect(row.getByText(/which calls itself “helper”/)).toHaveCount(1);
      await shoot(page, "project-closed-task", vp.name);

      // On a laptop the menu's choice goes away with its popover, so focus comes back
      // to More when the form closes.
      if (vp.name === "laptop") {
        const more = page.getByRole("button", {
          name: `More for ${data.t("Build the shed")}`,
        });
        await more.click();
        await page.getByRole("button", { name: "Change the project" }).click();
        await page
          .getByRole("dialog")
          .getByRole("button", { name: "Cancel" })
          .click();
        await expect(more).toBeFocused();
      }
      await noRef(page);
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
        .getByRole("button", { name: data.t("Permit filing"), exact: true })
        .click();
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
      const quote = section(page, "Needs you")
        .getByRole("listitem")
        .filter({ hasText: data.t("Fence quote") });
      await expect(quote).not.toContainText("On hold");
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
      await page.getByLabel("Find a party").fill("oak fence");
      await expect(section(page, "Firms")).toContainText(
        data.t("Oak Fence Co"),
      );
      await page.getByLabel("Find a party").fill("");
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
          name: data.t("Order metal sheets"),
          exact: true,
        })
        .click();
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
      await expect(page.locator("main")).toContainText(data.t("Front porch"));
    });
  });
}
