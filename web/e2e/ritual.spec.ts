/**
 * The monthly ritual through the pages: Alice and Bob each upload October, Alice
 * reviews and tags a row and edits a split, checks the budget, links Bob's transfer
 * as October's settlement on Settle Up, and locks the month; an upload into the
 * locked month is then refused with its reason.
 *
 * Needs, on a fresh database:
 *   1. The API:  TRACKER__OPEN=true uv run uvicorn src.interface.api.app:app --port 8021
 *   2. Vite:     BROWSER=none VITE_API_TARGET=http://localhost:8021 pnpm --prefix web exec vite --port 5194
 *   3. Run:      E2E_BASE_URL=http://localhost:5194 E2E_API_URL=http://localhost:8021 \
 *                  pnpm --prefix web exec playwright test e2e/ritual.spec.ts
 */

import { expect, type Locator, type Page, test } from "@playwright/test";
import { login, setupCouple, signedIn, VIEWPORTS } from "./helpers";

const HEADER =
  "Date,Merchant,Category,Account,Original Statement,Notes,Amount,Tags";

function csv(rows: string[]): Buffer {
  return Buffer.from(`${[HEADER, ...rows].join("\n")}\n`);
}

// Bob owes Alice 184.10 once she shares the hardware bill and takes 40% of
// the power bill; Alice owes Bob 36.00. The transfer pays the 148.10 between.
const ALICE_OCTOBER = csv([
  "2026-10-02,Corner Grocer,Groceries,Alice Card,CORNER GROCER,,-84.20,shared",
  "2026-10-05,Lantern Cafe,Restaurants & Bars,Alice Card,LANTERN CAFE,,-46.00,shared",
  "2026-10-08,City Power,Gas & Electric,Alice Card,CITY POWER,,-120.00,shared",
  "2026-10-11,Bookshop,Shopping,Alice Card,BOOKSHOP,,-22.50,",
  "2026-10-14,Hardware Barn,Home Improvement,Alice Card,HARDWARE BARN,,-64.00,",
  "2026-10-18,Movie House,Entertainment & Recreation,Alice Card,MOVIE HOUSE,,-30.00,shared",
  "2026-10-25,Venmo,Transfer,Alice Checking,VENMO FROM BOB,,148.10,",
]);
const BOB_OCTOBER = csv([
  "2026-10-03,Market Hall,Groceries,Bob Card,MARKET HALL,,-60.00,shared",
  "2026-10-06,Pharmacy,Shopping,Bob Card,PHARMACY,,-18.00,",
  "2026-10-12,Bakery,Groceries,Bob Card,BAKERY,,-12.00,shared",
  "2026-10-15,Climbing Gym,Entertainment & Recreation,Bob Card,CLIMBING GYM,,-40.00,",
  "2026-10-20,Garage,Shopping,Bob Card,GARAGE,,-9.00,",
  "2026-10-25,Venmo,Transfer,Bob Checking,VENMO TO ALICE,,-148.10,",
]);
const LATE_ROW = csv([
  "2026-10-30,Corner Grocer,Groceries,Alice Card,CORNER GROCER,,-15.00,shared",
]);

async function chooseCsv(page: Page, name: string, data: Buffer) {
  await page.goto("/upload");
  await page
    .locator('input[type="file"]')
    .setInputFiles({ name, mimeType: "text/csv", buffer: data });
  await page.getByRole("button", { name: "Preview CSV" }).click();
}

/** Uploads a month through the page: preview, unfold the rest, confirm. */
async function uploadMonth(
  page: Page,
  name: string,
  data: Buffer,
  rows: { total: number; lastMerchant: string },
) {
  await chooseCsv(page, name, data);
  const preview = page.getByRole("region", { name: "Preview" });
  await expect(preview).toContainText(`${rows.total} new transactions`);
  await expect(preview.getByRole("row")).toHaveCount(6);
  await preview
    .getByRole("button", { name: `Show ${rows.total - 5} more` })
    .click();
  await expect(
    preview.getByRole("row", { name: new RegExp(rows.lastMerchant) }),
  ).toBeVisible();
  await page.getByRole("button", { name: /Confirm/ }).click();
  await expect(
    page.getByRole("heading", { name: "Upload Complete" }),
  ).toBeVisible();
  await expect(page.getByRole("main")).toContainText(
    `New${rows.total}Updated0`,
  );
}

/** Opens a row's editor, applies `edit` to it, and saves. */
async function editRow(
  page: Page,
  merchant: string,
  edit: (editor: Locator) => Promise<void>,
) {
  await page.getByRole("row", { name: new RegExp(merchant) }).click();
  const editor = page
    .getByRole("row")
    .filter({ has: page.getByLabel("Split") });
  await edit(editor);
  await editor.getByRole("button", { name: "Save Changes" }).click();
  await expect(editor).toBeHidden();
}

test.use({ actionTimeout: 10_000 });

test("the monthly ritual, from upload to a locked month", async ({
  browser,
}) => {
  test.setTimeout(120_000);
  await setupCouple();
  const alice = await (
    await signedIn(browser, await login("Alice"), VIEWPORTS[1])
  ).newPage();
  const bob = await (
    await signedIn(browser, await login("Bob"), VIEWPORTS[1])
  ).newPage();

  await test.step("each uploads October", async () => {
    await uploadMonth(alice, "alice-october.csv", ALICE_OCTOBER, {
      total: 7,
      lastMerchant: "Venmo",
    });
    await uploadMonth(bob, "bob-october.csv", BOB_OCTOBER, {
      total: 6,
      lastMerchant: "Venmo",
    });
  });

  await test.step("Alice reviews and tags a row and edits a split", async () => {
    await alice.goto("/transactions?year=2026&month=10");
    await editRow(alice, "Hardware Barn", async (editor) => {
      await editor.getByText("Household", { exact: true }).click();
      const tags = editor.getByLabel("Tags");
      await tags.fill("shared");
      await tags.press("Enter");
      await editor.getByLabel("Split").fill("50");
    });
    await expect(
      alice.getByRole("row", { name: /Hardware Barn/ }),
    ).toContainText("50%$32.00$32.00");

    await editRow(alice, "City Power", (editor) =>
      editor.getByLabel("Split").fill("40"),
    );
    await expect(alice.getByRole("row", { name: /City Power/ })).toContainText(
      "40%$48.00$72.00",
    );
  });

  await test.step("Alice budgets Food & Dining and sees October's spending", async () => {
    await alice.goto("/budget?year=2026&month=10");
    await alice.getByRole("button", { name: "Add budget" }).click();
    await alice.getByLabel("Category group").fill("Food");
    await alice.getByRole("option", { name: "Food & Dining" }).click();
    await alice.getByLabel("Monthly amount").fill("400");
    await alice.getByRole("button", { name: "Save Budget" }).click();
    await expect(alice.getByRole("main")).toContainText(
      /Food & Dining.*\$202\.20.*\$400\.00/,
    );
  });

  await test.step("Alice links Bob's transfer as October's settlement", async () => {
    await alice.goto("/settle?year=2026&month=10");
    const summary = alice.getByRole("region", { name: "Settlement summary" });
    await expect(summary).toContainText("Bob owes Alice $148.10");
    await alice
      .getByRole("checkbox", { name: /Venmo \$148\.10.*Bob → Alice/ })
      .check();
    await alice
      .getByRole("button", {
        name: "Mark as settlement for Oct 2026 ($148.10)",
      })
      .click();
    await expect(
      alice.getByRole("button", {
        name: "October 2026 No balance settled Oct 25",
      }),
    ).toBeVisible();

    await alice.goto("/");
    await expect(
      alice
        .getByRole("region", { name: "Month History" })
        .getByRole("row", { name: /October 2026/ }),
    ).toContainText("No balancesettled Oct 25");
  });

  await test.step("Alice locks October; an upload into it is refused", async () => {
    await alice.goto("/settle?year=2026&month=10");
    await alice.getByRole("button", { name: "Lock Month" }).click();
    await expect(
      alice.getByRole("button", { name: "Unlock Month" }),
    ).toBeVisible();

    await chooseCsv(alice, "alice-late.csv", LATE_ROW);
    await alice.getByRole("button", { name: /Confirm/ }).click();
    await expect(alice.getByRole("alert")).toHaveText(
      "October 2026 is finalized. Unfinalize it to make changes.",
    );
  });
});
