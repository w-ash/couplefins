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
import type { FakeHome } from "../src/dev/home-api";

export const API = process.env.E2E_API_URL ?? "http://localhost:8021";
const PASSWORD = "password";
const SHOTS = process.env.E2E_SHOTS;

export const VIEWPORTS = [
  { name: "phone", width: 390, height: 844 },
  { name: "laptop", width: 1280, height: 800 },
] as const;

/** The desktop widths Home is checked at: a laptop, where an open panel folds the sidebar, and wide. */
export const DESKTOP = [
  { name: "laptop", width: 1440, height: 900 },
  { name: "wide", width: 1920, height: 1080 },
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

/** A new item of Home; returns its id. */
export async function addItem(
  api: APIRequestContext,
  data: Record<string, unknown>,
): Promise<string> {
  return (await post<{ id: string }>(api, "/home/items", data)).id;
}

/**
 * A new service token's secret, issued by the context's person. An agent token acts for
 * `forPersonId`. Each call names its token anew, so reruns and workers never clash.
 */
export async function tokenSecret(
  api: APIRequestContext,
  role: "agent-write" | "sync",
  forPersonId?: string,
): Promise<string> {
  const { secret } = await post<{ secret: string }>(api, "/tokens", {
    current_password: PASSWORD,
    name: `${role}-${Date.now()}-${Math.floor(Math.random() * 1e6)}`,
    role,
    for_person_id: forPersonId,
  });
  return secret;
}

const MCP_VERSION = "2026-07-28";

/** One MCP tool call under an agent token; fails on an error result. Returns its payload. */
export async function agentTool<T = Record<string, unknown>>(
  api: APIRequestContext,
  secret: string,
  name: string,
  args: Record<string, unknown>,
): Promise<T> {
  const res = await api.post("/mcp", {
    headers: {
      Authorization: `Bearer ${secret}`,
      "MCP-Protocol-Version": MCP_VERSION,
      "Mcp-Method": "tools/call",
      "Mcp-Name": name,
      Accept: "application/json, text/event-stream",
    },
    data: {
      jsonrpc: "2.0",
      id: 1,
      method: "tools/call",
      params: {
        name,
        arguments: args,
        _meta: {
          "io.modelcontextprotocol/protocolVersion": MCP_VERSION,
          "io.modelcontextprotocol/clientCapabilities": {},
        },
      },
    },
  });
  expect(res.status(), await res.text()).toBe(200);
  const body = await res.json();
  const payload = JSON.parse(body.result.content[0].text);
  expect(body.result.isError ?? false, JSON.stringify(payload)).toBe(false);
  return payload;
}

/** A capture the sync job sends for a person; returns its id. */
export async function sendCapture(
  api: APIRequestContext,
  syncSecret: string,
  personId: string,
  text: string,
): Promise<string> {
  const res = await api.post("/api/ext/v1/notices/captures", {
    headers: { Authorization: `Bearer ${syncSecret}` },
    data: {
      person_id: personId,
      event_id: `${text}-${Date.now()}-${Math.floor(Math.random() * 1e6)}`,
      text,
      at: new Date().toISOString(),
    },
  });
  expect(res.ok(), await res.text()).toBe(true);
  return (await res.json()).id;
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

export function cells(row: ReturnType<Page["getByRole"]>) {
  return row.getByRole("cell");
}

/** A title as a literal inside a regular expression. */
function escapeRegExp(text: string): string {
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

/**
 * Each serious or critical axe violation on the page, as its rule and the nodes it hit.
 * A row being dragged is faded on purpose, so it is left out: it is checked at rest.
 */
export async function blockingViolations(page: Page): Promise<string[]> {
  const { violations } = await new AxeBuilder({ page })
    .exclude("tr.opacity-40")
    .analyze();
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
async function expectAccessible(page: Page, name: string) {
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

// -- The dev fixture route --

const FONT_CDNS =
  /^https:\/\/([a-z]+\.(fontshare|gstatic)|fonts\.googleapis)\.com\//;
/** The CDNs' font files and stylesheets, each fetched once for all of a worker's pages. */
const fontFiles = new Map<string, Promise<{ body: Buffer; type: string }>>();

async function fontFile(url: string, headers: Record<string, string>) {
  const answer = await fetch(url, { headers });
  if (!answer.ok) throw new Error(`${url} answered ${answer.status}`);
  return {
    body: Buffer.from(await answer.arrayBuffer()),
    type: answer.headers.get("content-type") ?? "",
  };
}

/**
 * Serves the page's fonts from those fetched before: a page draws nothing till its
 * stylesheets arrive, and a CDN can hold one back for longer than a test may take.
 */
async function keepFonts(page: Page) {
  await page.route(FONT_CDNS, async (route) => {
    const request = route.request();
    const url = request.url();
    // The headers name the browser, by which the CDN picks the format.
    const file = fontFiles.get(url) ?? fontFile(url, request.headers());
    fontFiles.set(url, file);
    const { body, type } = await file;
    await route.fulfill({
      body,
      contentType: type,
      headers: { "access-control-allow-origin": "*" },
    });
  });
}

/**
 * Opens a fixture scenario in `scheme` and waits until it has drawn and the steps it
 * takes after its first paint (marked pending) have landed. The browser's clock is
 * fixed, so dates the web words do not move between runs.
 */
export async function openScenario(
  page: Page,
  name: string,
  scheme: "light" | "dark" = "light",
) {
  await page.clock.setFixedTime("2026-12-17T10:00:00Z");
  await keepFonts(page);
  await page.goto(`/dev/home?scenario=${name}&theme=${scheme}`);
  await page.locator(`[data-scenario-ready="${name}"]`).waitFor();
  await page.locator("[data-scenario-pending]").waitFor({ state: "detached" });
}

// -- Home's table and record panel --

/** The toast that holds `words`. */
export function toast(page: Page, words: string): Locator {
  return page.getByRole("status").filter({ hasText: words });
}

/** A Home table's row, by its title's exact words. */
export function homeRow(page: Page, title: string): Locator {
  return page.locator("tr[data-row-id]").filter({
    has: page.locator("th[scope=row]").getByText(title, { exact: true }),
  });
}

/** A row of the phone's Home list, by words of its title. */
export function phoneRow(page: Page, title: string): Locator {
  return page.locator("li[data-row-id]").filter({ hasText: title });
}

/** A Home table's group header, by its label: the button that folds it. */
export function groupHeader(page: Page, label: string): Locator {
  return page.getByRole("button", {
    name: new RegExp(`^${escapeRegExp(label)}, \\d+$`),
  });
}

/** The record panel beside a Home list. */
export function recordPanel(page: Page): Locator {
  return page.getByRole("complementary", { name: "Details" });
}

/** Opens a row's record in the panel by a click on the row, in its title cell beside the link. */
export async function openRow(page: Page, title: string) {
  await homeRow(page, title)
    .locator("th[scope=row]")
    .click({ position: { x: 2, y: 2 } });
  await expect(recordPanel(page).getByRole("heading", { level: 2 })).toHaveText(
    title,
  );
}

/** Presses a row's grip and moves 8 px, so its drag starts. */
export async function startDrag(page: Page, row: Locator) {
  await row.hover();
  const grip = await row.getByRole("button", { name: /^Move / }).boundingBox();
  if (!grip) throw new Error("The row has no grip");
  const x = grip.x + grip.width / 2;
  const y = grip.y + grip.height / 2;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x, y + 4, { steps: 2 });
  await page.mouse.move(x, y + 8, { steps: 2 });
}

/**
 * Moves the pointer over a target's upper or lower quarter, or its middle, and waits two
 * frames, so the drop line shows. Keep the target out of the pane's auto-scroll zone:
 * 180 px, or a quarter of the pane, from its top and bottom.
 */
export async function moveOver(
  page: Page,
  target: Locator,
  part: "upper" | "middle" | "lower",
) {
  const box = await target.boundingBox();
  if (!box) throw new Error("The target has no box");
  const x = box.x + Math.min(240, box.width / 2);
  const y =
    box.y + box.height * { upper: 0.25, middle: 0.5, lower: 0.75 }[part];
  await page.mouse.move(x, y, { steps: 10 });
  await page.mouse.move(x, y + 1);
  await page.evaluate(
    () =>
      new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))),
  );
}

/** A Home table's row titles, in the order shown. */
export function rowTitles(page: Page): Promise<(string | null)[]> {
  return page
    .locator("tr [data-row-title]")
    .evaluateAll((titles) => titles.map((t) => t.textContent));
}

// -- A change shown in place --

/**
 * What a change may do to focus: keep it on its control; or, as its row leaves, leave it
 * for the nearest row's title in the list, or the list's heading once no row is left;
 * or `own`, a rule the caller checks after.
 */
export type FocusRule = "kept" | "left" | "own";

/** A row's title, as the app's `ROW_TITLES` (`components/home/table/cells.tsx`). */
const ROW_TITLES = "[data-row-id] [data-row-title], li[data-row-id] > a[href]";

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
 * Runs `change` and checks it showed where the reader is: in every frame `row` stayed
 * within 1 px on screen and `scroller` kept its scroll; `row`, if it was there before,
 * is the same element after, in the scroller's view; focus, as the act left it, follows
 * `focus` while the change lands; the URL and the open panel's record are unchanged; and
 * nothing showed a loading state (`aria-busy` outside a button, a status named Loading,
 * a spinner outside a button).
 */
export async function expectInPlace(
  page: Page,
  {
    scroller = page.locator("main"),
    row,
    focus = "kept",
    name = "the change",
  }: {
    scroller?: Locator;
    row: Locator;
    focus?: FocusRule;
    name?: string;
  },
  change: { act: () => Promise<void>; done: () => Promise<void> },
) {
  const url = page.url();
  const panel = await panelTitle(page);
  const before = (await row.count()) ? await row.elementHandle() : null;
  const box = await scroller.elementHandle();
  await row.evaluate((el, pane) => {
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
    description: `${name}: scroll drift ${drift(watched.scrolls)} px, row drift ${drift(watched.anchors)} px`,
  });
  expect(drift(watched.anchors), `${name}: the view moved`).toBeLessThanOrEqual(
    1,
  );
  expect(
    drift(watched.scrolls),
    `${name}: the scroll moved`,
  ).toBeLessThanOrEqual(1);
  expect(watched.loading, `${name}: a loading state showed`).toEqual([]);
  expect(page.url(), `${name}: the URL changed`).toBe(url);
  expect(await panelTitle(page), `${name}: the panel changed`).toBe(panel);
  if (before) {
    expect(
      await before.evaluate((el) => el.isConnected),
      `${name}: the row remounted`,
    ).toBe(true);
  }
  await expect(row, `${name}: the row left the view`).toBeInViewport();
  const focusAfter = await focusOf(page);
  if (focus === "kept") {
    // The same element, even when its name changed; else the same words, as a remount gives.
    const same = await focused.evaluate((el) => el === document.activeElement);
    if (!same) expect(focusAfter, `${name}: focus moved`).toBe(focusBefore);
  } else if (focus === "left") {
    const left = await scroller.evaluate((pane, titles) => {
      const a = document.activeElement;
      if (a?.matches(titles) && pane.contains(a)) return "a row's title";
      if (a?.tagName === "H1" && !pane.querySelector(titles)) {
        return "the heading of an empty list";
      }
      return a?.outerHTML.slice(0, 120) ?? "nothing";
    }, ROW_TITLES);
    expect(
      ["a row's title", "the heading of an empty list"],
      `${name}: focus moved`,
    ).toContain(left);
  }
}

// -- An edit that moves nothing --

/** Everything in view that an edit must leave where it is: each element's box, by what it is. */
interface Places {
  boxes: Record<string, string>;
  scrollers: string[];
}

/** The boxes, scrollers and window scroll of the page as it stands, less the toast and any layer. */
function placesOf(cell: Element): Places {
  const WATCHED =
    "main, aside, table, thead tr, thead th, tr[data-row-id], tr[data-row-id] > *, tr[data-group-key], th[scope=rowgroup], li[data-row-id], section, h1, h2, h3, dt, dd, dl, header, nav, [data-home-pane], button[aria-expanded]";
  const shown = [...document.querySelectorAll<HTMLElement>(WATCHED)].filter(
    (el) => {
      const box = el.getBoundingClientRect();
      return (
        !cell.contains(el) &&
        !el.closest(
          'dialog, body > [role="menu"], body > [role="dialog"], body > [role="listbox"]',
        ) &&
        box.height > 0 &&
        box.bottom > 0 &&
        box.top < window.innerHeight
      );
    },
  );
  const boxes: Places["boxes"] = {};
  const seen = new Map<string, number>();
  for (const el of [cell, ...shown]) {
    const own =
      el === cell
        ? "the cell"
        : `${el.tagName.toLowerCase()} ${el.getAttribute("data-row-id") ?? el.closest("[data-row-id]")?.getAttribute("data-row-id") ?? el.id ?? ""}`;
    const at = seen.get(own) ?? 0;
    seen.set(own, at + 1);
    const { x, y, width, height } = el.getBoundingClientRect();
    boxes[`${own} ${at}`] = `${x},${y} ${width}x${height}`;
  }
  const scrollers = [...document.querySelectorAll<HTMLElement>("*")]
    .filter(
      (el) =>
        /auto|scroll/.test(getComputedStyle(el).overflowY) &&
        el.tagName !== "TEXTAREA" &&
        !el.closest('dialog, [role="menu"], [role="dialog"], [role="listbox"]'),
    )
    .map(
      (el) =>
        `${el.tagName} ${el.scrollTop} ${el.clientWidth} ${el.scrollHeight}`,
    );
  scrollers.push(`window ${window.scrollX},${window.scrollY}`);
  return { boxes, scrollers };
}

/** A named step of an edit. */
export type Step = [name: string, act: () => Promise<unknown>];

/**
 * Runs an edit's steps and checks, with no tolerance, that none moved anything: after
 * each, the box of `cell` and of every row, header, field, heading, section and table in
 * view, the panel's box, each scroller's scroll and size, and the window's scroll are as
 * they were before the first. Nor may the browser report a layout shift whose source is
 * outside the cell and the toast, one right after input included. It reports none of a few
 * px, so one that small that comes and goes within a step is not seen.
 */
export async function expectStill(page: Page, cell: Locator, steps: Step[]) {
  const node = await cell.elementHandle();
  if (!node) throw new Error("There is no cell to edit");
  await node.evaluate((el) => {
    const w = window as unknown as {
      shifts: string[];
      shiftsOf?: PerformanceObserver;
    };
    w.shifts = [];
    // Another cell's, from a call before.
    w.shiftsOf?.disconnect();
    const observer = new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        const { sources } = entry as PerformanceEntry & {
          sources: { node: Node | null }[];
        };
        for (const { node } of sources) {
          const at = node instanceof Element ? node : node?.parentElement;
          if (!at || el.contains(at)) continue;
          if (at.closest('[role="status"], .toast-enter')) continue;
          // A layer places itself before it first shows.
          if (
            at.closest('dialog, body > [role="menu"], body > [role="dialog"]')
          )
            continue;
          w.shifts.push(at.outerHTML.slice(0, 160));
        }
      }
    });
    observer.observe({ type: "layout-shift", buffered: false });
    w.shiftsOf = observer;
  });
  const before = await node.evaluate(placesOf);
  for (const [name, act] of steps) {
    await act();
    // Two frames, so what the step drew is laid out.
    await page.evaluate(
      () =>
        new Promise((r) =>
          requestAnimationFrame(() => requestAnimationFrame(r)),
        ),
    );
    const after = await node.evaluate(placesOf);
    expect(after.boxes, `${name}: a box moved`).toEqual(before.boxes);
    expect(after.scrollers, `${name}: a scroller moved`).toEqual(
      before.scrollers,
    );
    expect(
      await page.evaluate(
        () => (window as unknown as { shifts: string[] }).shifts,
      ),
      `${name}: a layout shift`,
    ).toEqual([]);
  }
}

/** What a test asks of the fixture route's house (`src/dev/home-api.ts`). */
export const fakeHome = {
  refuse: (page: Page, value: string, words: string) =>
    page.evaluate(
      ([value, words]) => window.fakeHome.refuse(value, words),
      [value, words],
    ),
  slow: (page: Page, ms: number) =>
    page.evaluate((ms) => window.fakeHome.slow(ms), ms),
  change: (page: Page, id: string, values: Parameters<FakeHome["change"]>[1]) =>
    page.evaluate(([id, values]) => window.fakeHome.change(id, values), [
      id,
      values,
    ] as const),
  writes: (page: Page) => page.evaluate(() => window.fakeHome.writes),
};
declare global {
  interface Window {
    fakeHome: FakeHome;
  }
}
