/**
 * Shared setup for the e2e specs: the API as Alice and Bob, signed-in browsers, and shots.
 *
 * Every spec logs in, and the API counts logins in memory per name and address (10),
 * per address (30), and per name everywhere (50) in each 15 minutes. Start the API with
 * AUTH__LOGIN_ATTEMPTS_PER_NAME, AUTH__LOGIN_ATTEMPTS_PER_ADDRESS, and
 * AUTH__LOGIN_ATTEMPTS_PER_NAME_EVERYWHERE set to 1000, or restart it, before running
 * the specs again within 15 minutes.
 */

import { join } from "node:path";
import AxeBuilder from "@axe-core/playwright";
import {
  type APIRequestContext,
  type Browser,
  type BrowserContext,
  expect,
  type Page,
  request,
} from "@playwright/test";

export const API = process.env.E2E_API_URL ?? "http://localhost:8021";
export const PASSWORD = "password";
const SHOTS = process.env.E2E_SHOTS;

export const VIEWPORTS = [
  { name: "phone", width: 390, height: 844 },
  { name: "laptop", width: 1280, height: 800 },
] as const;

export function daysFromNow(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

/** An API context with no session; a rerun finds the couple already set up. */
export async function setupCouple(): Promise<APIRequestContext> {
  const anon = await request.newContext({ baseURL: API });
  await anon.post("/api/v1/persons/setup", {
    data: {
      name1: "Alice",
      name2: "Bob",
      password1: PASSWORD,
      password2: PASSWORD,
    },
  });
  return anon;
}

export async function login(name: string): Promise<APIRequestContext> {
  const api = await request.newContext({ baseURL: API });
  const res = await api.post("/api/v1/auth/login", {
    data: { name, password: PASSWORD },
  });
  expect(res.status(), await res.text()).toBe(200);
  return api;
}

export async function personId(
  api: APIRequestContext,
  name: string,
): Promise<string> {
  const persons = (await (await api.get("/api/v1/persons/")).json()) as {
    id: string;
    name: string;
  }[];
  return persons.find((p) => p.name === name)?.id as string;
}

export async function post<T = string>(
  api: APIRequestContext,
  path: string,
  data: unknown,
): Promise<T> {
  const res = await api.post(`/api/v1${path}`, { data });
  expect(res.ok(), await res.text()).toBe(true);
  return res.json();
}

/** Uploads a Monarch CSV as the context's person. */
export async function uploadCsv(
  api: APIRequestContext,
  name: string,
  buffer: Buffer,
) {
  const res = await api.post("/api/v1/uploads/", {
    multipart: { file: { name, mimeType: "text/csv", buffer } },
  });
  expect(res.ok(), await res.text()).toBe(true);
}

export async function signedIn(
  browser: Browser,
  as: APIRequestContext,
  viewport: { width: number; height: number },
): Promise<BrowserContext> {
  return browser.newContext({
    storageState: await as.storageState(),
    viewport,
  });
}

export function section(page: Page, name: string) {
  return page.getByRole("region", { name });
}

export function cells(row: ReturnType<Page["getByRole"]>) {
  return row.getByRole("cell");
}

/** A title as a literal inside a regular expression. */
export function escapeRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/**
 * Each page scrolls inside `main`; let it grow so a full-page shot holds it all, and hide
 * the phone's fixed bottom bar, which would sit over the middle of a tall shot.
 */
const UNSCROLL =
  'main{overflow:visible!important}.h-screen{height:auto!important;min-height:100vh;overflow:visible!important}nav[aria-label="Mobile navigation"]{display:none!important}';

/** Fails when the page is wider than its viewport, so it would scroll sideways. */
export async function expectNoSideScroll(page: Page) {
  const widths = await page.evaluate(() => ({
    viewport: window.innerWidth,
    document: document.documentElement.scrollWidth,
    main: document.querySelector("main")?.scrollWidth ?? 0,
  }));
  expect(widths.document, `${page.url()} page width`).toBeLessThanOrEqual(
    widths.viewport,
  );
  expect(widths.main, `${page.url()} main width`).toBeLessThanOrEqual(
    widths.viewport,
  );
}

/** Each serious or critical axe violation on the page, as its rule and the nodes it hit. */
export async function blockingViolations(page: Page): Promise<string[]> {
  const { violations } = await new AxeBuilder({ page }).analyze();
  return violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map(
      (v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`,
    );
}

/**
 * Fails, without stopping the test, on each serious or critical axe violation on the
 * page in the color scheme it shows.
 */
export async function expectAccessible(page: Page, name: string) {
  expect
    .soft(await blockingViolations(page), `${name} accessibility`)
    .toEqual([]);
}

/**
 * Waits for the page's fonts, then fails unless Satoshi loaded. Satoshi comes from the
 * Fontshare CDN, so without the network a shot would silently show a fallback font.
 */
export async function expectSatoshi(page: Page) {
  const loaded = await page.evaluate(async () => {
    await document.fonts.ready;
    return [...document.fonts].some(
      (face) =>
        face.family.replaceAll('"', "") === "Satoshi" &&
        face.status === "loaded",
    );
  });
  expect(loaded, "Satoshi loaded from the Fontshare CDN").toBe(true);
}

/**
 * Checks the page does not scroll sideways, then passes axe light and dark, and saves
 * it in each scheme to `E2E_SHOTS`; the checks run even when that is unset.
 */
export async function shoot(page: Page, name: string, width: string) {
  await expectNoSideScroll(page);
  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    await page.waitForFunction(
      (dark) => document.documentElement.classList.contains("dark") === dark,
      scheme === "dark",
    );
    // Let color transitions finish before reading colors.
    await page.waitForTimeout(150);
    await expectAccessible(page, `${name} ${width} ${scheme}`);
    if (!SHOTS) continue;
    const style = await page.addStyleTag({ content: UNSCROLL });
    await page.screenshot({
      path: join(SHOTS, `${name}-${width}-${scheme}.png`),
      fullPage: true,
    });
    await style.evaluate((el) => (el as Element).remove());
  }
  await page.emulateMedia({ colorScheme: "light" });
}
