/**
 * Runs one fixture scenario, light and dark, and prints the review shots it saved.
 *
 * Usage, from web/: pnpm shot <scenario> [laptop|wide|phone]   (default laptop)
 * Needs Vite running (`BROWSER=none pnpm dev`, or set E2E_BASE_URL); no API.
 */
import { spawnSync } from "node:child_process";
import { existsSync, rmSync } from "node:fs";
import { resolve } from "node:path";

const [scenario, project = "laptop"] = process.argv.slice(2);
if (!scenario) {
  console.error("Usage: pnpm shot <scenario> [laptop|wide|phone]");
  process.exit(2);
}

const folder = resolve("screenshots/home");
const shots = ["light", "dark"].map((scheme) =>
  resolve(folder, `${scenario}-${project}-${scheme}.png`),
);
for (const shot of shots) rmSync(shot, { force: true });

const pattern = scenario.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const run = spawnSync(
  "playwright",
  [
    "test",
    "e2e/home-table.fixture.spec.ts",
    `--project=${project}`,
    "--grep",
    ` ${pattern} (light|dark)$`,
  ],
  { stdio: "inherit", env: { ...process.env, E2E_SHOTS: folder } },
);

for (const shot of shots.filter((s) => existsSync(s))) console.log(shot);
process.exit(run.status ?? 1);
