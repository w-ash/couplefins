/**
 * Plan figures on the Work pages end to end, at phone width and laptop width: a snapshot
 * pushed with a money-push token shows in the area view and on a decision's options.
 *
 * Needs a fresh database with the tracker open (`TRACKER__OPEN=true`), the API, and Vite,
 * as `work.spec.ts` describes; run with E2E_BASE_URL and E2E_API_URL set.
 * Set E2E_SHOTS to a folder to also save screenshots of each page, light and dark.
 *
 * Each width seeds its own items and pushes its own snapshot, named with the width; the
 * newest push is the one the pages show, so each width checks right after its push. Its
 * titles differ from `work.spec.ts`'s, so the two specs can run side by side.
 */

import { join } from "node:path";
import {
  type APIRequestContext,
  type BrowserContext,
  expect,
  type Page,
  request,
  test,
} from "@playwright/test";

const API = process.env.E2E_API_URL ?? "http://localhost:8021";
const SHOTS = process.env.E2E_SHOTS;
const PASSWORD = "password";

const VIEWPORTS = [
  { name: "phone", width: 390, height: 844 },
  { name: "laptop", width: 1280, height: 800 },
] as const;

const AS_OF = new Date().toISOString().slice(0, 10);
const AS_OF_LABEL = `From the plan model, as of ${new Intl.DateTimeFormat(
  "en-US",
  { month: "short", day: "numeric", year: "numeric" },
).format(new Date(`${AS_OF}T00:00:00`))}`;

let alice: APIRequestContext;
let pusher: APIRequestContext;
let reader: APIRequestContext;
let aliceId: string;

async function post<T = string>(
  api: APIRequestContext,
  path: string,
  data: unknown,
): Promise<T> {
  const res = await api.post(`/api/v1${path}`, { data });
  expect(res.ok(), await res.text()).toBe(true);
  return res.json();
}

/** A context that sends a service token on every request. */
async function bearer(
  role: string,
  scopes: string[],
): Promise<APIRequestContext> {
  const { secret } = await post<{ secret: string }>(alice, "/tokens", {
    name: `${role}-e2e-${Date.now()}`,
    role,
    scopes,
  });
  return request.newContext({
    baseURL: API,
    extraHTTPHeaders: { Authorization: `Bearer ${secret}` },
  });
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
  alice = await request.newContext({ baseURL: API });
  const res = await alice.post("/api/v1/auth/login", {
    data: { name: "Alice", password: PASSWORD },
  });
  expect(res.status(), await res.text()).toBe(200);
  const persons = (await (await alice.get("/api/v1/persons/")).json()) as {
    id: string;
    name: string;
  }[];
  aliceId = persons.find((p) => p.name === "Alice")?.id as string;
  pusher = await bearer("money-push", ["snapshots:write"]);
  reader = await bearer("sync", ["tracker:read"]);
});

// -- Fixtures: invented work and plan figures for Alice and Bob --

interface Seeded {
  deck: string;
  decision: string;
  cedar: string;
  t: (title: string) => string;
}

async function seed(tag: string): Promise<Seeded> {
  const t = (title: string) => `${title} (${tag})`;
  const item = (data: Record<string, unknown>) =>
    post(alice, "/work/items", { why: "Seeded for the test", ...data });
  const deck = await item({
    type: "project",
    title: t("Build the deck"),
    fields: { owner_person_id: aliceId, area_key: `yard-${tag}` },
  });
  await item({ type: "task", title: t("Set the footings"), parent_id: deck });
  const decision = await item({
    type: "decision",
    title: t("Deck boards"),
    parent_id: deck,
    fields: { owner_person_id: aliceId, pick: "one" },
  });
  const cedar = await item({
    type: "option",
    title: t("Cedar boards"),
    parent_id: decision,
  });
  await item({
    type: "option",
    title: t("Composite boards"),
    parent_id: decision,
  });
  return { deck, decision, cedar, t };
}

/** Each seeded item's ref, by title, as the plan model would name it. Refs come in
 * order, so a rerun's newer item with the same title wins. */
async function refs(): Promise<Map<string, string>> {
  const res = await reader.get("/api/ext/v1/tracker/export");
  expect(res.ok(), await res.text()).toBe(true);
  const body = (await res.json()) as {
    items: { ref: string; title: string }[];
  };
  return new Map(body.items.map((i) => [i.title, i.ref]));
}

async function push(data: Seeded, tag: string) {
  const ref = await refs();
  const line = (
    key: string,
    title: string,
    label: string,
    figures: Record<string, string>,
  ) => ({
    line_key: `${key}-${tag}`,
    area_key: `yard-${tag}`,
    label,
    item_ref: ref.get(data.t(title)),
    ...figures,
  });
  const res = await pusher.put("/api/ext/v1/money/snapshots", {
    data: {
      as_of: AS_OF,
      areas: [
        {
          area_key: `yard-${tag}`,
          name: `Yard (${tag})`,
          budget: "10000.00",
          committed: "2500.50",
          forecast: "10700.00",
        },
        {
          area_key: `kitchen-${tag}`,
          name: `Kitchen (${tag})`,
          budget: "24000.00",
          committed: "0",
          forecast: "22000.00",
          spent: "1250.00",
        },
      ],
      lines: [
        line("L1", "Cedar boards", "Cedar planks", {
          low: "1200.00",
          high: "1800.00",
          basis: "quote",
          forecast: "1500.00",
        }),
        line("L2", "Cedar boards", "Stainless screws", {
          low: "150.00",
          high: "250.00",
          committed: "180.00",
          forecast: "200.00",
        }),
        line("L3", "Composite boards", "Composite planks", {
          low: "900.00",
          high: "1100.00",
        }),
        line("L4", "Set the footings", "Concrete", {
          low: "600.00",
          high: "800.00",
          committed: "700.00",
          forecast: "700.00",
        }),
      ],
    },
  });
  expect(res.ok(), await res.text()).toBe(true);
  expect((await res.json()).unmatched).toEqual([]);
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

function cells(row: ReturnType<Page["getByRole"]>) {
  return row.getByRole("cell");
}

for (const vp of VIEWPORTS) {
  test.describe(`Plan figures at ${vp.name} width`, () => {
    test.describe.configure({ mode: "serial" });
    let data: Seeded;
    let context: BrowserContext;
    let page: Page;

    test.beforeAll(async ({ browser }) => {
      data = await seed(vp.name);
      await push(data, vp.name);
      context = await browser.newContext({
        storageState: await alice.storageState(),
        viewport: { width: vp.width, height: vp.height },
      });
      page = await context.newPage();
    });

    test.afterAll(async () => {
      await context.close();
    });

    test("the area view shows the pushed figures, labeled with their date", async () => {
      await page.goto("/work");
      await page.getByRole("link", { name: "Views" }).click();
      await page.getByRole("link", { name: "Areas", exact: true }).click();
      await expect(page).toHaveURL(/\/work\/areas$/);
      const areas = page.getByRole("region", { name: "Plan figures" });
      await expect(areas).toContainText(AS_OF_LABEL);
      const yard = areas.getByRole("listitem", { name: `Yard (${vp.name})` });
      await expect(yard).toContainText("Budget$10,000.00");
      await expect(yard).toContainText("Committed$2,500.50");
      await expect(yard).toContainText("Forecast$10,700.00");
      await expect(yard).not.toContainText("Spent");
      // Each open item count is the one the API serves.
      const served = (await (await alice.get("/api/v1/work/areas")).json()) as {
        areas: { name: string; open_items: number }[];
      };
      const open = (name: string) =>
        served.areas.find((a) => a.name === name)?.open_items ?? -1;
      expect(open(`Yard (${vp.name})`)).toBeGreaterThan(0);
      await expect(yard).toContainText(
        `${open(`Yard (${vp.name})`)} open item`,
      );
      const kitchen = areas.getByRole("listitem", {
        name: `Kitchen (${vp.name})`,
      });
      await expect(kitchen).toContainText("Spent$1,250.00");
      await expect(kitchen).toContainText("0 open items");
      await shoot(page, "areas", vp.name);
    });

    test("an option's cost lines and their sum show on the decision page", async () => {
      await page.goto(`/work/decisions/${data.decision}`);
      const costs = page.getByRole("region", { name: "Costs" });
      await expect(costs).toContainText(AS_OF_LABEL);
      const cedar = costs.getByRole("table", {
        name: `Cost lines for ${data.t("Cedar boards")}`,
      });
      await expect(
        cells(cedar.getByRole("row", { name: /Cedar planks/ })),
      ).toHaveText(["$1,200.00", "$1,800.00", "—", "$1,500.00"]);
      await expect(
        cells(cedar.getByRole("row", { name: /Stainless screws/ })),
      ).toHaveText(["$150.00", "$250.00", "$180.00", "$200.00"]);
      await expect(cells(cedar.getByRole("row", { name: /Sum/ }))).toHaveText([
        "$1,350.00",
        "$2,050.00",
        "$180.00",
        "$1,700.00",
      ]);
      await shoot(page, "decision-costs", vp.name);

      // Choosing Cedar boards drops Composite boards; its line stays, marked.
      await post(alice, `/work/decisions/${data.decision}/choose`, {
        option_ids: [data.cedar],
        outcome: null,
        why: "Cheaper to start",
      });
      const composite = costs.getByRole("table", {
        name: `Cost lines for ${data.t("Composite boards")}`,
      });
      await expect(composite).toContainText("Dropped");
      await expect(
        cells(composite.getByRole("row", { name: /Composite planks/ })),
      ).toHaveText(["$900.00", "$1,100.00", "—", "—"]);
      await shoot(page, "decision-costs-dropped", vp.name);
    });

    test("the project page shows its items' lines", async () => {
      await page.goto(`/work/projects/${data.deck}`);
      const costs = page.getByRole("region", { name: "Costs" });
      await expect(costs).toContainText(AS_OF_LABEL);
      await expect(
        costs.getByRole("table", {
          name: `Cost lines for ${data.t("Set the footings")}`,
        }),
      ).toContainText("Concrete");
      await shoot(page, "project-costs", vp.name);
    });
  });
}
