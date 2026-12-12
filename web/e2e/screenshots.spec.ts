/**
 * Every route at phone and laptop widths, on Alice's and Bob's October: none may
 * scroll sideways or fail axe, and each is saved light and dark for visual review.
 * The sign-in card is checked the same way.
 *
 * Usage:
 *   1. Start the API and Vite on a fresh database with the tracker open and the login
 *      limits raised: TRACKER__OPEN=true AUTH__LOGIN_ATTEMPTS_PER_NAME=1000
 *      AUTH__LOGIN_ATTEMPTS_PER_ADDRESS=1000
 *      AUTH__LOGIN_ATTEMPTS_PER_NAME_EVERYWHERE=1000 pnpm dev
 *   2. Run screenshots:       pnpm screenshots
 *   3. Review:                open screenshots/
 */
import { test } from "@playwright/test";
import {
  login,
  setupCouple,
  shoot,
  signedIn,
  uploadCsv,
  VIEWPORTS,
} from "./helpers";
import { ALICE_OCTOBER, BOB_OCTOBER } from "./october";

const ROUTES = [
  { path: "/", name: "dashboard" },
  { path: "/transactions", name: "transactions" },
  { path: "/settle", name: "settle-up" },
  { path: "/budget", name: "budget" },
  { path: "/insights", name: "insights" },
  { path: "/house", name: "house" },
  { path: "/upload", name: "upload" },
  { path: "/settings", name: "settings" },
  { path: "/work", name: "work" },
  { path: "/ask", name: "ask" },
];

// 10 routes, 2 viewports, each settling for half a second, then checked and shot twice.
test.setTimeout(240_000);

test("capture all pages", async ({ browser }) => {
  await setupCouple();
  const alice = await login("Alice");
  await uploadCsv(alice, "alice-october.csv", ALICE_OCTOBER);
  await uploadCsv(await login("Bob"), "bob-october.csv", BOB_OCTOBER);
  const context = await signedIn(browser, alice, VIEWPORTS[0]);
  const page = await context.newPage();

  for (const viewport of VIEWPORTS) {
    await page.setViewportSize(viewport);

    for (const route of ROUTES) {
      await page.goto(route.path);
      await page.waitForLoadState("networkidle");
      // Extra settle time for animations
      await page.waitForTimeout(500);
      await shoot(page, route.name, viewport.name);
    }
  }
  await context.close();
});

test("capture the sign-in card", async ({ browser }) => {
  await setupCouple();
  for (const viewport of VIEWPORTS) {
    const context = await browser.newContext({ viewport });
    const page = await context.newPage();
    await page.goto("/");
    await page.getByRole("heading").first().waitFor();
    await shoot(page, "sign-in", viewport.name);
    await context.close();
  }
});
