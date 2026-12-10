/**
 * The Work views (map, timeline, areas, places, decision tree) end to end, at phone width
 * and laptop width, against a running app.
 *
 * Needs, on a database with the tracker open (`TRACKER__OPEN=true`):
 *   1. The API:  uv run uvicorn src.interface.api.app:app --port 8061
 *   2. Vite:     VITE_API_TARGET=http://localhost:8061 pnpm --prefix web exec vite --port 5261
 *   3. Run:      E2E_BASE_URL=http://localhost:5261 E2E_API_URL=http://localhost:8061 \
 *                  pnpm --prefix web exec playwright test e2e/work-visuals.spec.ts
 * Set E2E_SHOTS to a folder to also save screenshots of each view, light and dark.
 *
 * Everything is seeded through the API. Each width seeds its own items, named with the
 * width; the plan model's figures are pushed once, with a money-push token.
 */

import { join } from "node:path";
import {
  type APIRequestContext,
  expect,
  type Page,
  request,
  test,
} from "@playwright/test";

const API = process.env.E2E_API_URL ?? "http://localhost:8061";
const SHOTS = process.env.E2E_SHOTS;
const PASSWORD = "password";
const WHY = { why: "Seeded for the test" };
const RUN = Date.now().toString(36).slice(-3);

const VIEWPORTS = [
  { name: "phone", width: 390, height: 844 },
  { name: "laptop", width: 1280, height: 800 },
] as const;

function daysFromNow(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

let alice: APIRequestContext;

async function post<T = string>(path: string, data: unknown): Promise<T> {
  const res = await alice.post(`/api/v1${path}`, { data });
  expect(res.ok(), await res.text()).toBe(true);
  return res.json();
}

async function setDate(id: string, kind: string, value: string, why: string) {
  const res = await alice.put(`/api/v1/work/items/${id}/dates/${kind}`, {
    data: { value, source: "the builder's plan", why },
  });
  expect(res.ok(), await res.text()).toBe(true);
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
  const login = await alice.post("/api/v1/auth/login", {
    data: { name: "Alice", password: PASSWORD },
  });
  expect(login.status(), await login.text()).toBe(200);

  // The plan model's push: the yard drifts to 7% over its budget.
  const issued = await post<{ secret: string }>("/tokens", {
    name: `plan-model-${Date.now()}`,
    role: "money-push",
    scopes: ["snapshots:write"],
    expires: "365d",
  });
  for (const [asOf, committed, forecast] of [
    [daysFromNow(-28), "1000.00", "9800.00"],
    [daysFromNow(-14), "2500.00", "10300.00"],
    [daysFromNow(0), "4000.00", "10700.00"],
  ]) {
    const res = await anon.put("/api/ext/v1/money/snapshots", {
      headers: { Authorization: `Bearer ${issued.secret}` },
      data: {
        as_of: asOf,
        areas: [
          {
            area_key: "yard",
            name: "Yard",
            budget: "10000.00",
            committed,
            forecast,
            spent: null,
          },
          {
            area_key: "kitchen",
            name: "Kitchen",
            budget: "50000.00",
            committed: "12000.00",
            forecast: "48000.00",
            spent: null,
          },
        ],
        lines: [],
      },
    });
    expect(res.ok(), await res.text()).toBe(true);
  }
});

interface Seeded {
  shed: string;
  beds: string;
  t: (title: string) => string;
}

/** A shed waiting on a fence, a moved date, milestones, a dropped blocker, and places. */
async function seed(width: string): Promise<Seeded> {
  // A rerun seeds new items; the run's mark keeps each title unique.
  const t = (title: string) => `${title} (${width} ${RUN})`;
  const me = (await (await alice.get("/api/v1/auth/me")).json()) as {
    id: string;
  };
  const item = (data: Record<string, unknown>) =>
    post("/work/items", { ...WHY, ...data });
  const shed = await item({
    type: "project",
    title: t("Build the shed"),
    fields: { owner_person_id: me.id },
  });
  const fence = await item({
    type: "project",
    title: t("Fix the fence"),
    fields: { owner_person_id: me.id },
  });
  const quote = await item({
    type: "task",
    title: t("Fence quote"),
    parent_id: fence,
  });
  await setDate(quote, "finish", daysFromNow(9), "The firm said next week");
  const pad = await item({
    type: "task",
    title: t("Pour the pad"),
    parent_id: shed,
  });
  // The first finish is the baseline; the second moves it.
  await setDate(pad, "start", daysFromNow(4), "The plan");
  await setDate(pad, "finish", daysFromNow(8), "The plan");
  await setDate(pad, "finish", daysFromNow(15), "The concrete comes later");
  await post(`/work/items/${pad}/links`, { ...WHY, blocker_id: fence });
  const frame = await item({
    type: "task",
    title: t("Frame done"),
    parent_id: shed,
  });
  await setDate(frame, "finish", daysFromNow(20), "The plan");
  const inspect = await item({
    type: "task",
    title: t("Inspection"),
    parent_id: shed,
  });
  await setDate(inspect, "start", daysFromNow(26), "The council's slot");
  await setDate(inspect, "finish", daysFromNow(26), "The council's slot");
  const oldPaint = await item({
    type: "task",
    title: t("Order the old paint"),
    parent_id: shed,
  });
  const paint = await item({
    type: "task",
    title: t("Paint the shed"),
    parent_id: shed,
  });
  await post(`/work/items/${paint}/links`, { ...WHY, blocker_id: oldPaint });
  const dropped = await alice.patch(`/api/v1/work/items/${oldPaint}`, {
    data: { ...WHY, changes: { status: "dropped" } },
  });
  expect(dropped.ok(), await dropped.text()).toBe(true);
  await item({ type: "task", title: t("Sort the screws"), parent_id: shed });

  const beds = await item({
    type: "decision",
    title: t("Garden beds"),
    parent_id: shed,
    fields: { owner_person_id: me.id, pick: "any" },
  });
  for (const [option, work] of [
    ["Raised beds", "Build the beds"],
    ["Herb spiral", "Gather stones"],
  ]) {
    const id = await item({
      type: "option",
      title: t(option),
      parent_id: beds,
    });
    await item({ type: "task", title: t(work), parent_id: id });
  }

  const yard = await post<{ id: string }>("/work/places", {
    ...WHY,
    name: t("Back yard"),
  });
  await post("/work/places", { ...WHY, name: t("Garage") });
  for (const id of [pad, quote]) {
    await post(`/work/items/${id}/places`, { ...WHY, place_id: yard.id });
  }
  return { shed, beds, t };
}

/**
 * Each page scrolls inside `main`; let it grow so a full-page shot holds it all, and hide
 * the phone's fixed bottom bar, which would sit over the middle of a tall shot.
 */
const UNSCROLL =
  'main{overflow:visible!important}.h-screen{height:auto!important;overflow:visible!important}nav[aria-label="Mobile navigation"]{display:none!important}';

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
  test.describe(`Work views at ${vp.name} width`, () => {
    test.describe.configure({ mode: "serial" });
    let data: Seeded;
    let page: Page;

    test.beforeAll(async ({ browser }) => {
      data = await seed(vp.name);
      const context = await browser.newContext({
        storageState: await alice.storageState(),
        viewport: { width: vp.width, height: vp.height },
      });
      page = await context.newPage();
    });

    test.afterAll(async () => {
      await page.context().close();
    });

    test("the first view links to the map, and the map draws the chain", async () => {
      await page.goto("/work");
      await page
        .getByRole("link", { name: "Map, timeline, areas, places" })
        .click();
      await expect(page).toHaveURL(/\/work\/map$/);
      await page
        .getByLabel("Show")
        .selectOption({ label: data.t("Build the shed") });
      const map = page.getByRole("img", { name: "Dependency map" });
      await expect(map).toBeVisible();
      await expect(
        map.getByRole("link", {
          name: new RegExp(`^${escape(data.t("Pour the pad"))},`),
        }),
      ).toBeAttached();
      await expect(
        map.locator('[data-edge][data-kind="blocker"]'),
      ).not.toHaveCount(0);
      await expect(map.locator('[data-edge][data-broken="true"]')).toHaveCount(
        1,
      );
      await page.getByText(/^Links in words/).click();
      const links = page.getByRole("list", { name: "Links" });
      await expect(links).toContainText(
        `${data.t("Pour the pad")} waits on ${data.t("Fix the fence")}`,
      );
      await expect(links).toContainText(
        `Broken: ${data.t("Order the old paint")} is Dropped`,
      );
      await shoot(page, "map", vp.name);
    });

    test("the timeline shows the moved date and each milestone", async () => {
      await page.getByRole("link", { name: "Timeline", exact: true }).click();
      const list = page.getByRole("list", { name: "Dated work" });
      const pad = list
        .getByRole("listitem")
        .filter({ hasText: data.t("Pour the pad") });
      await expect(pad).toContainText("Finish moved from");
      await expect(pad).toContainText("7 days later");
      await expect(pad.locator('[data-mark="baseline"]')).toBeVisible();
      for (const title of ["Frame done", "Inspection"]) {
        const row = list
          .getByRole("listitem")
          .filter({ hasText: data.t(title) });
        await expect(row).toContainText("Milestone");
        await expect(row.locator('[data-mark="milestone"]')).toBeVisible();
      }
      await expect(
        page.getByText(/open tasks? with no dates, not drawn/),
      ).toBeVisible();
      await shoot(page, "timeline", vp.name);
    });

    test("the areas show each trend and its band", async () => {
      await page.getByRole("link", { name: "Areas", exact: true }).click();
      const yard = page.getByRole("region", { name: "Yard" });
      await expect(yard).toContainText("5–10% over");
      await expect(yard).toContainText("Forecast 7.0% over budget");
      await expect(page.getByRole("region", { name: "Kitchen" })).toContainText(
        "Within budget",
      );
      await shoot(page, "areas", vp.name);
    });

    test("the places show open items by state, and an empty place as clear", async () => {
      await page.getByRole("link", { name: "Places", exact: true }).click();
      const yard = page.getByRole("region", { name: data.t("Back yard") });
      await expect(
        yard.getByRole("listitem", { name: "Blocked: 1" }),
      ).toContainText(data.t("Pour the pad"));
      await expect(
        yard.getByRole("listitem", { name: "Ready: 1" }),
      ).toContainText(data.t("Fence quote"));
      await expect(
        page.getByRole("region", { name: data.t("Garage") }),
      ).toContainText("Clear");
      await shoot(page, "places", vp.name);
    });

    test("a decision draws as a tree of its options and their work", async () => {
      await page.goto(`/work/decisions/${data.beds}`);
      const tree = page.getByRole("img", {
        name: `Tree of ${data.t("Garden beds")}`,
      });
      await expect(tree).toBeVisible();
      for (const title of [
        "Raised beds",
        "Herb spiral",
        "Build the beds",
        "Gather stones",
      ]) {
        await expect(
          tree.getByRole("link", {
            name: new RegExp(`^${escape(data.t(title))},`),
          }),
        ).toBeAttached();
      }
      await expect(tree.locator('[data-edge][data-kind="option"]')).toHaveCount(
        2,
      );
      await tree.scrollIntoViewIfNeeded();
      await shoot(page, "decision-tree", vp.name);
    });
  });
}

/** A title as a literal inside a regular expression. */
function escape(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
