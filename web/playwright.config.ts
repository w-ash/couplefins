import { defineConfig } from "@playwright/test";

/** The specs on the dev-only fixture route, which the laptop, wide and phone projects run. */
const FIXTURE_SPECS = [
  /home-.*\.fixture\.spec\.ts$/,
  /home-table.*\.spec\.ts$/,
];

/** What every fixture project shares, so a shot does not depend on the machine. */
const STABLE = {
  browserName: "chromium",
  deviceScaleFactor: 1,
  reducedMotion: "reduce",
  timezoneId: "UTC",
  locale: "en-US",
} as const;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  retries: 0,
  snapshotPathTemplate:
    "{testDir}/__screenshots__/{projectName}/{arg}-{platform}{ext}",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:5174",
  },
  projects: [
    {
      name: "e2e",
      testIgnore: FIXTURE_SPECS,
      use: {
        browserName: "chromium",
      },
    },
    {
      name: "laptop",
      testMatch: FIXTURE_SPECS,
      use: { ...STABLE, viewport: { width: 1440, height: 900 } },
    },
    {
      name: "wide",
      testMatch: FIXTURE_SPECS,
      use: { ...STABLE, viewport: { width: 1920, height: 1080 } },
    },
    {
      name: "phone",
      testMatch: FIXTURE_SPECS,
      use: {
        ...STABLE,
        viewport: { width: 390, height: 844 },
        isMobile: true,
        hasTouch: true,
      },
    },
  ],
  // Expect the dev server to already be running
  webServer: undefined,
});
