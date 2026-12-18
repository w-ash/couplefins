/**
 * The Ownership page on a phone keeps to the screen: nothing in it widens the
 * layout, so the page never scrolls sideways, and the bottom navigation and the
 * Money | Home switch stay.
 *
 * Needs, on a fresh database:
 *   1. The API:  AUTH__LOGIN_ATTEMPTS_PER_NAME=1000 \
 *                AUTH__LOGIN_ATTEMPTS_PER_ADDRESS=1000 \
 *                AUTH__LOGIN_ATTEMPTS_PER_NAME_EVERYWHERE=1000 uv run uvicorn src.interface.api.app:app --port 8021
 *   2. Vite:     VITE_API_TARGET=http://localhost:8021 pnpm --prefix web exec vite --port 5194
 *   3. Run:      E2E_BASE_URL=http://localhost:5194 E2E_API_URL=http://localhost:8021 \
 *                  pnpm --prefix web exec playwright test e2e/house-phone.spec.ts
 */

import { type APIRequestContext, expect, test } from "@playwright/test";
import {
  daysFromNow,
  expectNoSideScroll,
  login,
  post,
  setupCouple,
  signedIn,
  VIEWPORTS,
} from "./helpers";

let alice: APIRequestContext;

test.beforeAll(async () => {
  await setupCouple();
  alice = await login("Alice");

  // A real house, so the Upcoming rows carry their actions.
  const asset = await alice.put("/api/v1/house/asset", {
    data: {
      name: "Maple Street",
      repair_threshold: 500,
      qualifying_kinds: ["closing", "repair"],
    },
  });
  expect(asset.ok(), await asset.text()).toBe(true);
  const loan = await post<{ id: string }>(alice, "/house/loans", {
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

test("the Ownership page does not scroll sideways at 390 px", async ({
  browser,
}) => {
  const context = await signedIn(browser, alice, VIEWPORTS[0]);
  const page = await context.newPage();
  await page.goto("/ownership");
  await expect(
    page.getByRole("button", { name: /^Mark .* paid$/ }).first(),
  ).toBeVisible();

  await expectNoSideScroll(page);
  await expect(
    page.getByRole("navigation", { name: "Mobile navigation" }),
  ).toBeInViewport();
  await expect(
    page.getByRole("navigation", { name: "Tiers" }).first(),
  ).toBeInViewport();
  await expect(
    page.getByRole("region", { name: "House setup" }),
  ).toBeAttached();
  await context.close();
});
