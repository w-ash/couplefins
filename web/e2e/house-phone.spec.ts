/**
 * The House page on a phone keeps to the screen: nothing in it widens the
 * layout, so the page never scrolls sideways and the bottom navigation stays.
 *
 * Needs, on a fresh database:
 *   1. The API:  uv run uvicorn src.interface.api.app:app --port 8021
 *   2. Vite:     VITE_API_TARGET=http://localhost:8021 pnpm --prefix web exec vite --port 5194
 *   3. Run:      E2E_BASE_URL=http://localhost:5194 E2E_API_URL=http://localhost:8021 \
 *                  pnpm --prefix web exec playwright test e2e/house-phone.spec.ts
 */

import {
  type APIRequestContext,
  expect,
  request,
  test,
} from "@playwright/test";

const API = process.env.E2E_API_URL ?? "http://localhost:8021";
const PASSWORD = "password";

function daysFromNow(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

async function post(api: APIRequestContext, path: string, data: unknown) {
  const res = await api.post(`/api/v1${path}`, { data });
  expect(res.ok(), await res.text()).toBe(true);
  return res.json();
}

let alice: APIRequestContext;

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

  // A real house, so the Upcoming rows carry their actions.
  const asset = await alice.put("/api/v1/house/asset", {
    data: {
      name: "Maple Street",
      repair_threshold: 500,
      qualifying_kinds: ["closing", "repair"],
    },
  });
  expect(asset.ok(), await asset.text()).toBe(true);
  const loan = await post(alice, "/house/loans", {
    name: `Phone check loan ${Date.now()}`,
    lender: "Example Bank",
    kind: "amortizing",
    principal: 250000,
    annual_rate: 4.5,
    payment: 1266.71,
    term_months: 360,
    first_due_on: daysFromNow(20),
    statement_balance: 250000,
    statement_balance_as_of: daysFromNow(-10),
  });
  await post(alice, "/house/obligations", {
    kind: "loan_payment",
    description: "Monthly loan payment with a long description",
    amount: 1266.71,
    due_on: daysFromNow(20),
    late_after: daysFromNow(35),
    pays_from: "Joint checking",
    loan_id: loan.id,
  });
  await post(alice, "/house/obligations", {
    kind: "property_tax",
    description: "Property tax, second half",
    amount: 2400,
    is_estimate: true,
    due_on: daysFromNow(40),
    pays_from: "Tax reserve",
  });
});

test("the House page does not scroll sideways at 390 px", async ({
  browser,
}) => {
  const context = await browser.newContext({
    storageState: await alice.storageState(),
    viewport: { width: 390, height: 844 },
    isMobile: true,
    hasTouch: true,
  });
  const page = await context.newPage();
  await page.goto("/house");
  await expect(
    page.getByRole("button", { name: /^Mark .* paid$/ }).first(),
  ).toBeVisible();

  const widths = await page.evaluate(() => ({
    viewport: window.innerWidth,
    document: document.documentElement.scrollWidth,
    main: document.querySelector("main")?.scrollWidth ?? 0,
  }));
  expect(widths.viewport).toBe(390);
  expect(widths.document).toBeLessThanOrEqual(390);
  expect(widths.main).toBeLessThanOrEqual(390);
  await expect(
    page.getByRole("navigation", { name: "Mobile navigation" }),
  ).toBeInViewport();
  await context.close();
});
