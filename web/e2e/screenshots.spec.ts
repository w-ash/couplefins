/**
 * Screenshot capture script for visual UI review.
 *
 * Usage:
 *   1. Start the API and Vite (`pnpm dev`) on a database with the tracker open
 *   2. Run screenshots:       pnpm screenshots
 *   3. Review:                open screenshots/
 *
 * Captures every route in light + dark mode, phone + laptop viewports.
 * No assertions — this is a visual review tool, not a test suite.
 */
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { test } from "@playwright/test";
import { login, setupCouple, signedIn, VIEWPORTS } from "./helpers";

const SCREENSHOT_DIR = join(import.meta.dirname, "..", "screenshots");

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

const THEMES = ["light", "dark"] as const;

// 10 routes, 2 themes, 2 viewports, each settling for half a second.
test.setTimeout(180_000);

test("capture all pages", async ({ browser }) => {
  mkdirSync(SCREENSHOT_DIR, { recursive: true });
  await setupCouple();
  const context = await signedIn(browser, await login("Alice"), VIEWPORTS[0]);
  const page = await context.newPage();

  for (const theme of THEMES) {
    await page.emulateMedia({ colorScheme: theme });

    for (const viewport of VIEWPORTS) {
      await page.setViewportSize(viewport);

      for (const route of ROUTES) {
        await page.goto(route.path);
        await page.waitForLoadState("networkidle");
        // Extra settle time for animations
        await page.waitForTimeout(500);

        await page.screenshot({
          path: join(
            SCREENSHOT_DIR,
            `${route.name}-${theme}-${viewport.name}.png`,
          ),
          fullPage: true,
        });
      }
    }
  }
  await context.close();
});
