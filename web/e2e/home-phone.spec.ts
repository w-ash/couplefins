/**
 * Home on the phone shows each change where the reader is, with `<main>` the one
 * scroller: Done on a row deep in a list and its Undo, a dialog save from a record's
 * More and Back to the list's place, and a change from another session to a row in view.
 *
 * Needs, on a fresh database:
 *   1. The API:  AUTH__LOGIN_ATTEMPTS_PER_NAME=1000 \
 *                AUTH__LOGIN_ATTEMPTS_PER_ADDRESS=1000 \
 *                AUTH__LOGIN_ATTEMPTS_PER_NAME_EVERYWHERE=1000 uv run uvicorn src.interface.api.app:app --port 8021
 *   2. Vite:     BROWSER=none VITE_API_TARGET=http://localhost:8021 pnpm --prefix web exec vite --port 5194
 *   3. Run:      E2E_BASE_URL=http://localhost:5194 E2E_API_URL=http://localhost:8021 \
 *                  pnpm --prefix web exec playwright test e2e/home-phone.spec.ts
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
  expectInPlace,
  login,
  personId,
  phoneRow,
  setupCouple,
  signedIn,
  toast,
} from "./helpers";

const PHONE = { width: 390, height: 844 };
const WHY = "Seeded for the test";
const TASKS = 80;
const tag = `phone-${Date.now()}`;
const t = (title: string) => `${title} (${tag})`;
const pad = (i: number) => String(i).padStart(2, "0");

let alice: APIRequestContext;
const tasks: string[] = [];
let context: BrowserContext;
let page: Page;

test.describe.configure({ mode: "serial" });

test.beforeAll(async ({ browser }) => {
  test.setTimeout(180_000);
  await setupCouple();
  alice = await login("Alice");
  const aliceId = await personId(alice, "Alice");
  const project = await addItem(alice, {
    why: WHY,
    type: "project",
    title: t("Phone project"),
    fields: { owner_person_id: aliceId },
  });
  for (let i = 1; i <= TASKS; i++) {
    tasks.push(
      await addItem(alice, {
        why: WHY,
        type: "task",
        title: t(`Task ${pad(i)}`),
        parent_id: project,
      }),
    );
  }
  context = await signedIn(browser, alice, PHONE);
  page = await context.newPage();
});

test.afterAll(async () => {
  await context.close();
});

const main = () => page.locator("main");

/** A task's row in the phone's list, by its number. */
const row = (n: number) => phoneRow(page, t(`Task ${pad(n)}`));

/** Opens the Tasks page and puts task `n` in the middle of the screen. */
async function deepAt(n: number): Promise<Locator> {
  await page.goto("/home/tasks");
  await expect(row(n)).toBeAttached();
  await row(n).evaluate((el) => el.scrollIntoView({ block: "center" }));
  await page.waitForTimeout(150);
  expect(await main().evaluate((el) => el.scrollTop)).toBeGreaterThan(1000);
  return row(n);
}

test("phone: Done on a row deep in the list, then its Undo, show in place", async () => {
  const target = await deepAt(40);
  const title = t("Task 40");
  const above = row(39);
  const circle = target.getByRole("button", { name: `Mark done: ${title}` });
  await expectInPlace(
    page,
    { scroller: main(), row: above, focus: "left", name: "Done" },
    {
      act: () => circle.click(),
      done: async () => {
        await expect(toast(page, `${title}: done`)).toBeVisible();
        await expect(target).toHaveCount(0);
      },
    },
  );
  await expectInPlace(
    page,
    { scroller: main(), row: above, focus: "own", name: "Undo" },
    {
      act: () =>
        toast(page, `${title}: done`)
          .locator("..")
          .getByRole("button", { name: "Undo" })
          .click(),
      done: async () => {
        await expect(toast(page, `${title}: undone`)).toBeVisible();
        await expect(row(40)).toBeVisible();
      },
    },
  );
});

test("phone: a rename in place keeps the record still, and Back returns to the list's place", async () => {
  const target = await deepAt(50);
  const before = await main().evaluate((el) => el.scrollTop);
  await target.getByRole("link").click();
  const heading = page.getByRole("heading", { level: 1, name: t("Task 50") });
  await expect(heading).toBeVisible();

  const input = page.getByRole("textbox", { name: `Rename: ${t("Task 50")}` });
  await input.fill(t("Task 50 renamed"));
  const record = await main().evaluate((el) => el.scrollTop);
  await page.keyboard.press("Enter");
  await expect(toast(page, `${t("Task 50 renamed")}: renamed`)).toBeVisible();
  await expect(
    page.getByRole("heading", { level: 1, name: t("Task 50 renamed") }),
  ).toBeVisible();
  expect(await main().evaluate((el) => el.scrollTop)).toBe(record);

  await page.getByRole("button", { name: "Back to Tasks" }).click();
  await expect(
    page.getByRole("heading", { level: 1, name: "Tasks" }),
  ).toBeVisible();
  await expect(phoneRow(page, t("Task 50 renamed"))).toBeVisible();
  expect(await main().evaluate((el) => el.scrollTop)).toBe(before);
});

test("phone: an Add in its row at the list's foot, then its Undo", async () => {
  await page.goto("/home/tasks");
  const add = page
    .locator("section", {
      has: page.getByRole("button", { name: /^Phone project/ }),
    })
    .getByRole("textbox", { name: "Add task" });
  await add.evaluate((el) => el.scrollIntoView({ block: "center" }));
  const added = t("Added on the phone");
  await add.fill(added);
  await add.press("Enter");
  await expect(toast(page, `${added}: added`)).toBeVisible();
  await expect(phoneRow(page, added)).toBeVisible();
  await expect(add).toHaveValue("");
  await toast(page, `${added}: added`)
    .locator("..")
    .getByRole("button", { name: "Undo" })
    .click();
  await expect(toast(page, `${added}: undone`)).toBeVisible();
  await expect(phoneRow(page, added)).toHaveCount(0);
});

test("phone: a change from another session to a row in view shows in place", async () => {
  const target = await deepAt(30);
  await expectInPlace(
    page,
    { scroller: main(), row: target, focus: "own", name: "Live" },
    {
      act: async () => {
        const res = await alice.patch(`/api/v1/home/items/${tasks[29]}`, {
          data: {
            changes: { status: "on_hold" },
            expect: { status: "open" },
            why: WHY,
          },
        });
        expect(res.ok(), await res.text()).toBe(true);
      },
      done: async () => {
        await expect(target).toContainText("On hold");
      },
    },
  );
  // The row kept its place; the server's order may differ now.
  await expect(row(29)).toBeVisible();
});
