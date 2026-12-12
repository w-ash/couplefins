/**
 * The Work views (map, timeline, areas, places, decision tree) end to end, at phone width
 * and laptop width, against a running app.
 *
 * Needs, on a database with the tracker open (`TRACKER__OPEN=true`):
 *   1. The API:  AUTH__LOGIN_ATTEMPTS_PER_NAME=1000 \
 *                AUTH__LOGIN_ATTEMPTS_PER_ADDRESS=1000 \
 *                AUTH__LOGIN_ATTEMPTS_PER_NAME_EVERYWHERE=1000 uv run uvicorn src.interface.api.app:app --port 8061
 *   2. Vite:     VITE_API_TARGET=http://localhost:8061 pnpm --prefix web exec vite --port 5261
 *   3. Run:      E2E_BASE_URL=http://localhost:5261 E2E_API_URL=http://localhost:8061 \
 *                  pnpm --prefix web exec playwright test e2e/work-visuals.spec.ts
 * Set E2E_SHOTS to a folder to also save screenshots of each view, light and dark.
 *
 * Everything is seeded through the API. Each width seeds its own items, named with the
 * width; the plan model's figures are pushed once, with the sync job's token.
 */

import {
  type APIRequestContext,
  expect,
  type Page,
  test,
} from "@playwright/test";
import {
  daysFromNow,
  escapeRegExp,
  login,
  PASSWORD,
  post,
  setupCouple,
  shoot,
  signedIn,
  VIEWPORTS,
} from "./helpers";

const WHY = { why: "Seeded for the test" };
const RUN = Date.now().toString(36).slice(-3);

let alice: APIRequestContext;

async function setDate(id: string, kind: string, value: string, why: string) {
  const res = await alice.put(`/api/v1/work/items/${id}/dates/${kind}`, {
    data: { value, source: "the builder's plan", why },
  });
  expect(res.ok(), await res.text()).toBe(true);
}

test.beforeAll(async () => {
  const anon = await setupCouple();
  alice = await login("Alice");

  // The plan model's push: the yard drifts to 7% over its budget.
  const issued = await post<{ secret: string }>(alice, "/tokens", {
    current_password: PASSWORD,
    name: `plan-model-${Date.now()}`,
    role: "sync",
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
    post(alice, "/work/items", { ...WHY, ...data });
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
  await post(alice, `/work/items/${pad}/links`, { ...WHY, blocker_id: fence });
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
  await post(alice, `/work/items/${paint}/links`, {
    ...WHY,
    blocker_id: oldPaint,
  });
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

  const yard = await post<{ id: string }>(alice, "/work/places", {
    ...WHY,
    name: t("Back yard"),
  });
  await post(alice, "/work/places", { ...WHY, name: t("Garage") });
  for (const id of [pad, quote]) {
    await post(alice, `/work/items/${id}/places`, {
      ...WHY,
      place_id: yard.id,
    });
  }
  return { shed, beds, t };
}

for (const vp of VIEWPORTS) {
  test.describe(`Work views at ${vp.name} width`, () => {
    test.describe.configure({ mode: "serial" });
    let data: Seeded;
    let page: Page;

    test.beforeAll(async ({ browser }) => {
      data = await seed(vp.name);
      const context = await signedIn(browser, alice, vp);
      page = await context.newPage();
    });

    test.afterAll(async () => {
      await page.context().close();
    });

    test("the first view links to the map, and the map words and draws the chain", async () => {
      await page.goto("/work");
      await page.getByRole("link", { name: "Views" }).click();
      await expect(page).toHaveURL(/\/work\/map$/);
      await page
        .getByLabel("Show")
        .selectOption({ label: data.t("Build the shed") });

      await page.getByText("In words", { exact: true }).click();
      const words = page.getByRole("list", { name: "Links in words" });
      const row = (title: string) =>
        words.getByRole("listitem").filter({
          has: page.getByRole("link", {
            name: new RegExp(`^${escapeRegExp(data.t(title))}$`),
          }),
        });
      await expect(row("Pour the pad")).toContainText(
        `After: ${data.t("Fix the fence")} (Project)`,
      );
      await expect(row("Paint the shed")).toContainText(
        `After: ${data.t("Order the old paint")} (Dropped · broken link)`,
      );
      await shoot(page, "map-words", vp.name);

      await page.getByText("Drawing", { exact: true }).click();
      const map = page.getByRole("figure", { name: "Dependency map" });
      await expect(map).toBeVisible();
      await expect(
        map.getByRole("link", {
          name: new RegExp(`: ${escapeRegExp(data.t("Pour the pad"))},`),
        }),
      ).toBeAttached();
      await expect(
        map.locator('[data-edge][data-kind="blocker"]'),
      ).not.toHaveCount(0);
      await expect(map.locator('[data-edge][data-broken="true"]')).toHaveCount(
        1,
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
      const tree = page.getByRole("figure", {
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
            name: new RegExp(`: ${escapeRegExp(data.t(title))},`),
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
