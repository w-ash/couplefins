/**
 * Every route at phone and laptop widths: none may scroll sideways, and each is
 * saved light and dark for visual review.
 *
 * Usage:
 *   1. Start the API and Vite (`pnpm dev`) on a database with the tracker open
 *   2. Run screenshots:       pnpm screenshots
 *   3. Review:                open screenshots/
 */
import { test } from "@playwright/test";
import { login, setupCouple, shoot, signedIn, VIEWPORTS } from "./helpers";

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

// 10 routes, 2 viewports, each settling for half a second, then shot twice.
test.setTimeout(180_000);

test("capture all pages", async ({ browser }) => {
  await setupCouple();
  const context = await signedIn(browser, await login("Alice"), VIEWPORTS[0]);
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
