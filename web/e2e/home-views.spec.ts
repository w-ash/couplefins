/**
 * Plan by area on the Ownership page, and a place's page grouped by status, end to end
 * at laptop and wide widths, against a running app.
 *
 * Needs:
 *   1. The API:  AUTH__LOGIN_ATTEMPTS_PER_NAME=1000 \
 *                AUTH__LOGIN_ATTEMPTS_PER_ADDRESS=1000 \
 *                AUTH__LOGIN_ATTEMPTS_PER_NAME_EVERYWHERE=1000 uv run uvicorn src.interface.api.app:app --port 8061
 *   2. Vite:     BROWSER=none VITE_API_TARGET=http://localhost:8061 pnpm --prefix web exec vite --port 5261
 *   3. Run:      E2E_BASE_URL=http://localhost:5261 E2E_API_URL=http://localhost:8061 \
 *                  pnpm --prefix web exec playwright test e2e/home-views.spec.ts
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
  DESKTOP,
  daysFromNow,
  groupHeader,
  login,
  post,
  setupCouple,
  shoot,
  signedIn,
  tokenSecret,
} from "./helpers";

const WHY = { why: "Seeded for the test" };
const RUN = Date.now().toString(36).slice(-3);

let alice: APIRequestContext;

test.beforeAll(async () => {
  const anon = await setupCouple();
  alice = await login("Alice");

  // The plan model's push: the yard drifts to 7% over its budget.
  const sync = await tokenSecret(alice, "sync");
  for (const [asOf, committed, forecast] of [
    [daysFromNow(-28), "1000.00", "9800.00"],
    [daysFromNow(-14), "2500.00", "10300.00"],
    [daysFromNow(0), "4000.00", "10700.00"],
  ]) {
    const res = await anon.put("/api/ext/v1/money/snapshots", {
      headers: { Authorization: `Bearer ${sync}` },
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
  yard: string;
  garage: string;
  t: (title: string) => string;
}

/** A back yard holding a task blocked by a fence and a ready one; an empty garage. */
async function seed(width: string): Promise<Seeded> {
  // A rerun seeds new items; the run's mark keeps each title unique.
  const t = (title: string) => `${title} (${width} ${RUN})`;
  const me = (await (await alice.get("/api/v1/auth/me")).json()) as {
    id: string;
  };
  const item = (data: Record<string, unknown>) =>
    post(alice, "/home/items", { ...WHY, ...data });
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
  const pad = await item({
    type: "task",
    title: t("Pour the pad"),
    parent_id: shed,
  });
  await post(alice, `/home/items/${pad}/blockers`, {
    ...WHY,
    blocker_id: fence,
  });
  const yard = await post<{ id: string }>(alice, "/home/places", {
    ...WHY,
    name: t("Back yard"),
  });
  const garage = await post<{ id: string }>(alice, "/home/places", {
    ...WHY,
    name: t("Garage"),
  });
  for (const id of [pad, quote]) {
    await post(alice, `/home/items/${id}/places`, {
      ...WHY,
      place_id: yard.id,
    });
  }
  return { yard: yard.id, garage: garage.id, t };
}

for (const vp of DESKTOP) {
  test.describe(`Home views at ${vp.name} width`, () => {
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

    test("Plan by area shows each trend and its band", async () => {
      await page.goto("/ownership");
      const plan = page.getByRole("region", { name: "Plan by area" });
      const yard = plan.getByRole("region", { name: "Yard" });
      await expect(yard).toContainText("5–10% over");
      await expect(yard).toContainText("Forecast 7.0% over budget");
      await expect(plan.getByRole("region", { name: "Kitchen" })).toContainText(
        "Within budget",
      );
      await shoot(page, "areas", vp.name);
    });

    test("a place's page groups its open work by status; an empty place lists none", async () => {
      const { t } = data;
      await page.goto(`/home/places/${data.yard}`);
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(
        t("Back yard"),
      );
      await page.getByRole("button", { name: "Group" }).click();
      await page.getByRole("menuitemradio", { name: "Status" }).click();
      const group = (label: string) =>
        page.locator("tbody", { has: groupHeader(page, label) });
      await expect(group("After a step")).toContainText(t("Pour the pad"));
      await expect(group("Ready")).toContainText(t("Fence quote"));
      await shoot(page, "place", vp.name);

      await page.goto(`/home/places/${data.garage}`);
      const table = page.getByRole("table", { name: t("Garage") });
      await expect(table.getByRole("heading", { level: 2 })).toBeVisible();
      await expect(table.locator("tr[data-row-id]")).toHaveCount(0);
    });
  });
}
