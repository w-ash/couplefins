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
  type Locator,
  type Page,
  request,
  test,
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

// -- A change shown in place --

/** What a change may do to focus: keep it on its control, or leave it on the page or the toast. */
export type FocusRule = "kept" | "left" | "own";

/** The focused control, in words that survive its row's remount. */
function focusOf(page: Page) {
  return page.evaluate(() => {
    const a = document.activeElement;
    if (!a || a === document.body) return "body";
    // The toast's buttons sit beside its live region.
    if (a.parentElement?.querySelector(':scope > [role="status"]')) {
      return "toast";
    }
    const row = a.closest("li, tr");
    const id = row?.id || row?.getAttribute("data-row-id") || "no row";
    return `${a.textContent?.trim() || a.getAttribute("aria-label")} in ${id}`;
  });
}

/** The heading of the open record panel, or null when none is open. */
async function panelTitle(page: Page): Promise<string | null> {
  const heading = page
    .getByRole("complementary", { name: "Details" })
    .getByRole("heading", { level: 2 });
  return (await heading.count()) ? heading.first().textContent() : null;
}

interface Watched {
  scrolls: number[];
  anchors: number[];
  /** What showed as loading: a busy region, a loading status, or a spinner. */
  loading: string[];
}

/**
 * Runs `change` and checks it showed where the reader is: in every frame `anchor` (the
 * row by default) stayed within 1 px on screen and `scroller` kept its scroll; `row`, if
 * it was there before, is the same element after, in the scroller's view; focus, as the
 * act left it, follows `focus` while the change lands; the URL and the open panel's record are unchanged; and nothing showed a
 * loading state (`aria-busy` outside a button, a status named Loading, a spinner outside
 * a button). With `anchored`, the scroll may move by what the browser's scroll anchoring
 * adds to hold the anchor still as content above it changes.
 */
export async function expectInPlace(
  page: Page,
  {
    scroller = page.locator("main"),
    row,
    anchor = row,
    focus = "kept",
    anchored = false,
    name = "the change",
  }: {
    scroller?: Locator;
    row?: Locator;
    anchor?: Locator;
    focus?: FocusRule;
    anchored?: boolean;
    name?: string;
  },
  change: { act: () => Promise<void>; done: () => Promise<void> },
) {
  if (!anchor) throw new Error("expectInPlace needs a row or an anchor");
  const url = page.url();
  const panel = await panelTitle(page);
  const before = row && (await row.count()) ? await row.elementHandle() : null;
  const box = await scroller.elementHandle();
  await anchor.evaluate((el, pane) => {
    const w = window as unknown as { inPlace: Watched & { on: boolean } };
    w.inPlace = { scrolls: [], anchors: [], loading: [], on: true };
    // Every frame, whatever shows as loading: new nodes, or words and classes that
    // change in nodes already there.
    const scan = () => {
      for (const el of document.querySelectorAll<HTMLElement>(
        '[aria-busy="true"], .animate-spin, [role="status"]',
      )) {
        if (el.closest("button")) continue;
        const what =
          el.getAttribute("aria-busy") === "true"
            ? "aria-busy"
            : el.matches(".animate-spin")
              ? "spinner"
              : el.textContent?.trim() === "Loading"
                ? "Loading"
                : null;
        if (what && !w.inPlace.loading.includes(what)) {
          w.inPlace.loading.push(what);
        }
      }
    };
    const tick = () => {
      if (!w.inPlace.on) return;
      scan();
      w.inPlace.scrolls.push((pane as HTMLElement).scrollTop);
      w.inPlace.anchors.push(el.getBoundingClientRect().top);
      requestAnimationFrame(tick);
    };
    tick();
  }, box);

  await change.act();
  const focusBefore = await focusOf(page);
  const focused = await page.evaluateHandle(() => document.activeElement);
  await change.done();
  const watched = await page.evaluate(async () => {
    const frame = () => new Promise(requestAnimationFrame);
    await frame();
    await frame();
    const w = window as unknown as { inPlace: Watched & { on: boolean } };
    w.inPlace.on = false;
    return w.inPlace;
  });

  const drift = (values: number[]) =>
    Math.max(...values.map((v) => Math.abs(v - values[0])));
  test.info().annotations.push({
    type: "in place",
    description: `${name}: scroll drift ${drift(watched.scrolls)} px, anchor drift ${drift(watched.anchors)} px`,
  });
  expect(drift(watched.anchors), `${name}: the view moved`).toBeLessThanOrEqual(
    1,
  );
  if (!anchored) {
    expect(
      drift(watched.scrolls),
      `${name}: the scroll moved`,
    ).toBeLessThanOrEqual(1);
  }
  expect(watched.loading, `${name}: a loading state showed`).toEqual([]);
  expect(page.url(), `${name}: the URL changed`).toBe(url);
  expect(await panelTitle(page), `${name}: the panel changed`).toBe(panel);
  if (row) {
    if (before) {
      expect(
        await before.evaluate((el) => el.isConnected),
        `${name}: the row remounted`,
      ).toBe(true);
    }
    await expect(row, `${name}: the row left the view`).toBeInViewport();
  }
  const focusAfter = await focusOf(page);
  if (focus === "kept") {
    // The same element, even when its name changed; else the same words, as a remount gives.
    const same = await focused.evaluate((el) => el === document.activeElement);
    if (!same) expect(focusAfter, `${name}: focus moved`).toBe(focusBefore);
  } else if (focus === "left") {
    expect(["body", "toast"], `${name}: focus moved`).toContain(focusAfter);
  }
}
