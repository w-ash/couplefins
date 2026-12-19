/**
 * Home against the real API, end to end: it opens on Projects, Tasks lists the work, a
 * row opens in the panel, and Done from the circle shows its toast.
 *
 * Needs a fresh database, the API with the login limits raised (see helpers.ts), and
 * Vite pointed at it:
 *   E2E_BASE_URL=http://localhost:<vite> E2E_API_URL=http://localhost:<api> \
 *     pnpm exec playwright test e2e/home-smoke.spec.ts
 */
import { type APIRequestContext, expect, test } from "@playwright/test";
import { login, personId, post, setupCouple, signedIn } from "./helpers";

const WHY = { why: "Seeded for the test" };
const RUN = Date.now().toString(36).slice(-4);
const PROJECT = `Roof ${RUN}`;
const TASKS = [`Book a start date ${RUN}`, `Clear the gutters ${RUN}`];

let alice: APIRequestContext;

test.beforeAll(async () => {
  await setupCouple();
  alice = await login("Alice");
  const project = await post(alice, "/home/items", {
    ...WHY,
    type: "project",
    title: PROJECT,
    fields: { owner_person_id: await personId(alice, "Alice") },
  });
  for (const title of TASKS) {
    await post(alice, "/home/items", {
      ...WHY,
      type: "task",
      title,
      parent_id: project,
    });
  }
});

test("smoke: Home opens on Projects, and Done on a task shows its toast", async ({
  browser,
}) => {
  const context = await signedIn(browser, alice, { width: 1440, height: 900 });
  const page = await context.newPage();
  await page.goto("/home");
  await expect(page).toHaveURL(/\/home\/projects$/);
  await expect(
    page.getByRole("heading", { level: 1, name: "Projects" }),
  ).toBeVisible();
  await expect(page.getByRole("link", { name: PROJECT })).toBeVisible();

  await page
    .getByRole("navigation", { name: "App navigation" })
    .getByRole("link", { name: "Tasks" })
    .click();
  await expect(
    page.getByRole("heading", { level: 1, name: "Tasks" }),
  ).toBeVisible();
  const [title] = TASKS;
  await page.getByRole("link", { name: title }).click();
  const panel = page.getByRole("complementary", { name: "Details" });
  await expect(panel.getByRole("heading", { level: 2 })).toHaveText(title);

  await page
    .locator("tr[data-row-id]")
    .filter({ hasText: title })
    .getByRole("button", { name: `Mark done: ${title}` })
    .click();
  await expect(
    page.getByRole("status").filter({ hasText: `${title}: done` }),
  ).toBeVisible();
  await context.close();
});
