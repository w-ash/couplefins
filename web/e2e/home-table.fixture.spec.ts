/**
 * Every scenario of the dev-only fixture route, light and dark, on the laptop, wide and
 * phone projects: Satoshi must load, the page must not scroll sideways, and axe must find
 * nothing serious or critical. Scenarios with baselines for the project must match them.
 *
 * Needs only Vite (no API, no database): `BROWSER=none pnpm dev`, or another port with
 * E2E_BASE_URL. One scenario: `pnpm shot <scenario> [project]`. All of them:
 *   pnpm exec playwright test e2e/home-table.fixture.spec.ts --project=laptop --project=wide --project=phone
 * Set E2E_SHOTS to a folder to save review shots. Update baselines only on purpose, with
 * `--update-snapshots`, after reading the new shots.
 */
import { join } from "node:path";
import { expect, test } from "@playwright/test";
import { type BaselineProject, SCENARIOS } from "../src/dev/home-scenarios";
import {
  blockingViolations,
  expectNoSideScroll,
  expectSatoshi,
} from "./helpers";

const SHOTS = process.env.E2E_SHOTS;
/** The browser's clock, so dates the web words do not move between runs. */
const NOW = "2026-12-17T10:00:00Z";

for (const [name, scenario] of Object.entries(SCENARIOS)) {
  for (const scheme of ["light", "dark"] as const) {
    test(`${name} ${scheme}`, async ({ page }, info) => {
      await page.clock.setFixedTime(NOW);
      await page.emulateMedia({ colorScheme: scheme });
      await page.goto(`/dev/home?scenario=${name}&theme=${scheme}`);
      await page.locator(`[data-scenario-ready="${name}"]`).waitFor();
      // A scenario that clicks or types on mount marks itself pending until it is done.
      await page
        .locator("[data-scenario-pending]")
        .waitFor({ state: "detached" });
      await expect(page.locator("[data-scenario-error]")).toHaveCount(0);
      await expectSatoshi(page);

      const hover = page.locator("[data-shot-hover], [data-shot-press]");
      if (await hover.count()) await hover.first().hover();
      if (await page.locator("[data-shot-press]").count()) {
        await page.mouse.down();
      }
      // Focus from script, before any click, draws the keyboard's focus ring.
      await page.evaluate(() => {
        const marked = document.querySelector("[data-shot-focus]");
        const target = marked?.matches("a, button, input")
          ? marked
          : marked?.querySelector("input:checked, button, a");
        (target as HTMLElement | null | undefined)?.focus();
      });

      await expectNoSideScroll(page);
      expect(await blockingViolations(page), "accessibility").toEqual([]);

      if (SHOTS) {
        await page.screenshot({
          path: join(SHOTS, `${name}-${info.project.name}-${scheme}.png`),
          fullPage: true,
          animations: "disabled",
          caret: "hide",
        });
      }
      if (scenario.baselines.includes(info.project.name as BaselineProject)) {
        await expect(page).toHaveScreenshot(`${name}-${scheme}.png`, {
          fullPage: false,
          animations: "disabled",
          caret: "hide",
          // Rendering on this machine is deterministic, so any real change fails.
          maxDiffPixels: 25,
        });
      }
    });
  }
}
