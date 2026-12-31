# User Flows

What the couple is trying to accomplish with Couplefins, and what success looks like.

For enforcement rules, see [`.claude/rules/web-design-system.md`](../.claude/rules/web-design-system.md). For design rationale, see [`ui-identity.md`](ui-identity.md). For data model and accounting concepts, see [`domain.md`](domain.md).

---

## Persona

**Partner** (Alice or Bob)

Uses Monarch Money daily to track personal spending. Tags shared expenses with `shared` (and optional `sXX` split tags). Exports a CSV once a month. Tech comfort is high — this is a personal dev tool built by one of them.

Each person uses their own laptop and signs in there — Alice is always Alice on Alice's machine.

**Primary question**: "How much do I owe, or am I owed?"
**Secondary**: "Are we on budget?" and "How's this year going overall?"

---

## The Monthly Ritual

Everything in the app supports a monthly cycle with two phases.

Settlement itself doesn't follow a tidy monthly cadence: the couple always settles rent on the 1st, sometimes skips full reconciliation for a month or two, then clears everything with one catch-up payment. Every settlement records the months it covers as (year, month, amount) portions (v1.11.0) — one portion for the rent transfer, one per covered month for the catch-up lump — so mid-month payments, skipped months, and multi-month catch-ups all land where the couple meant them. The ritual below is the ideal shape, not a constraint.

### Solo prep (days before the together session)

Each person, on their own time:

1. Exports their Monarch CSV for the month
2. Uploads it to Couplefins
3. Reviews shared transactions — fixes miscategorized items, corrects split percentages, bulk-edits tags
4. Checks for unmapped categories and assigns them to groups

**Success**: Both uploads are in, data looks right. Ready for the together session.

### Together session (~15 minutes, side by side on separate laptops)

The couple sits down to:

1. Open the dashboard — see this year's balance, whether anything needs attention
2. Settle up — link the settlement transactions (Venmo, Zelle, etc.) and record what each covers; one catch-up transfer can cover several months
3. Review budget — are we on track this month? This year?
4. Finalize the months you've reviewed — lock them so nothing shifts (a skipped month can be locked too; it stays unsettled until a settlement covers it)
5. (Optional) Export adjustment CSVs to import back into Monarch for accurate personal spending

**Success**: The outstanding balance is settled, budget is reviewed, months are locked. The whole thing took fifteen minutes.

---

## Information Architecture

Two tiers, Money and Home, each with its own menu, plus Settings and a chat assistant panel (v1.20.0). A Money | Home switch heads the sidebar and, on a phone, a top bar; each half opens its tier's first page, and the tier shown is the one whose pages hold the current page. Settings sits at the foot of the menu in both tiers. On a phone, the bottom bar shows the tier's first four pages, and More holds the rest, Settings, and Ask.

**Money**, ordered by workflow:

| Page | Purpose | Ships in |
|---|---|---|
| **Dashboard** | "Now" view — settlement status, upload readiness, YTD overview, month history. Each card owns its own temporal context. | v0.2.1 |
| **Transactions** | Shared transaction table with search, filtering, bulk editing, category breakdown | v0.2.0 |
| **Settle Up** | Link settlement transactions, waive balances, finalization controls | v0.6.0 |
| **Budget** | Category group budgets, monthly + YTD views, progress indicators, spending charts. Category Groups at its foot (v1.20.0; before, in Settings) | v0.4.0 |
| **Insights** | Where the money went (Sankey / donut / bars with drill-down), spending over time (stacked months + group table with YoY), what moved this month; every figure links to its transactions (v1.13.2). Household / My Spending scope toggle (v1.12.0) | v0.7.0 |
| **Ownership** | The co-owned home: what each owner has put in, shares now and over time, loans, upcoming obligations, set-aside buckets, recent joint-account activity. Then Plan by area, each area's plan figures and trend (the Areas page before v1.20.0), and House setup (in Settings before v1.20.0). At `/ownership`; the House page at `/house` before v1.20.0 | v1.15.1 |
| **Upload** | CSV import: preview, confirm, re-upload. Drag-and-drop in v0.8.x. Accounts and Settlement Merchants at its foot (v1.20.0; before, in Settings) | v0.1.1 |

**Home**, the shared household work, its pages under `/home` (`/work` before v1.20.0):

| Page | Purpose | Ships in |
|---|---|---|
| **Projects** | Where `/home` lands: the projects as a table, grouped by phase (`/home/projects`). It took the place of the Overview, the first view of v1.17.5 to v1.20.1 | v1.20.2 |
| **Needs you** | What needs me now, in one table: To do, To decide, Inbox, Agent changes (`/home/needs-you`). Its count is the only one in the menu | v1.20.2 |
| **Tasks** | Every task as a table, with views as tabs: Open, Mine, Next 14 days, Waiting on others, By date, Done (`/home/tasks`) | v1.20.2 |
| **Decisions** | The decisions as a table: To decide, Decided, All (`/home/decisions`) | v1.20.2 |
| **People and firms** | The parties as a table, grouped by kind (`/home/people`; `/home/records`, with the places, before v1.20.2) | v1.17.5 |
| **Places** | The places as a table (`/home/places`) | v1.17.9 |
| **Inbox** | What came in from the daily notice: To file, Filed, Dismissed (`/home/captures`; Captures in v1.20.2). An Inbox entry is a `capture` in code and in the agent tools | v1.20.2 |
| **Agent changes** | The review of agent changes, with undo; a run of ten or more is one group (`/home/review`) | v1.17.5 |

Every Home page is a table with a search over it, and views, Filter, Group, and Columns on all but Needs you, which has search alone. A row opens its record in a panel beside the list, at the record's own URL (`/home/tasks/<id>`, `/home/projects/<id>`, and so on); "Open page" shows the record as a page, and a project's, phase's, person's or firm's, or place's page lists its work in the same table (v1.20.2).

**In neither tier:**

| Page | Purpose | Ships in |
|---|---|---|
| **Settings** | Account (appearance, chat personality, security, Monarch export, and both people's names), Tokens, and System. The Account page at `/account` folds in here (v1.20.0) | v0.1.3 |
| **Ask** *(panel)* | Chat assistant — natural language queries about spending, budgets, settlements. Right-edge panel on desktop, full-screen page on mobile. Optional (requires API key). | v1.5.0 |

The Dashboard has no date picker — it's a "now" view where each card owns its own temporal context (settlement shows the active month, stats show year-to-date, history shows trends). Other pages have their own date selectors as needed.

The Ask panel is not a sidebar navigation item — it lives in a separate right-edge tab on desktop because the left sidebar's mental model is "navigate to a page." The chat panel opens alongside the current page without navigating away. On mobile, it's a full-screen page in the "More" menu.

---

## User Stories

### Getting Started

One-time setup. The couple does this once and never thinks about it again.

**US-SETUP-1**: As a new user, I want to enter both our names so the app knows who we are.

- Given the app has no persons, when I open it, then I see a welcome screen with a name and a password for each person
- Given I enter two names and two passwords of at least 8 characters and submit, then both persons are created, each with their password
- Given I enter the same name twice, then I see a warning, and submitting is refused
- Given the couple is set up, then the setup screen is never offered again

**US-SETUP-2**: As a new user, I want to select which person I am so the app remembers me on this device.

> **Superseded (v0.11.0)** by US-AUTH-1: each person signs in with a password, or a linked Apple ID, and the session is a 7-day cookie; the app stores no identity in the browser. Setup takes both passwords. Original criteria preserved below for history.

- Given setup is complete, then I see a profile picker with both names as large selectable cards
- Given I select my name, then I'm redirected to the main app and my identity persists across sessions
- Given my stored identity no longer matches the database, then I see the picker again

---

### Signing In & Account Security

Each person has their own login.

**US-AUTH-1** (v0.11.0): As a partner, I want to log in with my name and password, so that only I act as me.

- Given I'm not logged in, then I see the login screen: I pick my name and enter my password
- Given the right password, then I'm logged in for 7 days on this device
- Given a wrong password, then I stay on the form and see "Invalid name or password"
- Given 10 attempts for my name from one network address within 15 minutes, right or wrong, then further attempts for my name from that address are refused until the window ends
- Given 30 attempts from one address within 15 minutes, for any names, then further attempts from it are refused until the window ends
- Given 50 attempts for my name from any addresses within 15 minutes, on devices not known for my name, then further such attempts are refused until the window ends, with a message to log in on a device I have used before
- Given I have logged in on this device before, when a stranger has used up those limits, even from my own network, then I still log in with my password on this device; it allows 20 attempts of its own in 15 minutes
- Given I change my password, my partner resets it, or I log out everywhere, then my other devices are no longer known and meet the limits above until I log in on them again

**US-AUTH-2** (v1.15.6): As a partner, I want to sign in with my Apple ID, so that I don't type a password.

- Given I'm logged in, when I enter my password, choose "Link Apple ID", under Account → Security and approve at Apple, then my Apple ID is linked (v1.20.0: Settings → Security; `/account` is gone)
- Given a wrong password, then linking does not start
- Given my Apple ID is linked, when I choose "Sign in with Apple" on the login screen, then I'm logged in
- Given an Apple ID nobody has linked, then signing in with it is refused with a message to log in with my password and link it first; it never creates a person
- Given an Apple ID my partner has linked, then I can't link it
- Given I unlink my Apple ID, then it no longer signs me in

**US-AUTH-3** (v0.11.0): As a partner, I want to change my password, so that I can replace one I think is known.

- Given my current password and a new one of at least 8 characters, confirmed, then my password changes
- Given a wrong current password, then the change is refused and I stay logged in
- Given the change succeeds, then every other device I'm logged in on is logged out, and this device stays logged in
- Given the change succeeds, then my Apple ID is unlinked, and I can link it again with my password

**US-AUTH-4** (v0.11.0): As a partner, I want to reset my partner's password, so that a forgotten password doesn't lock them out.

- Given my own password and a new password for my partner, confirmed, then their password changes
- Given a wrong own password, then the reset is refused and I stay logged in
- Given the reset succeeds, then every device my partner is logged in on is logged out
- Given the reset succeeds, then my partner's Apple ID is unlinked and their devices are no longer known

**US-AUTH-5**: As a partner, I want to log out everywhere, so that a lost device or a session I don't recognize stops working.

- Given I choose "Log Out Everywhere" under Account → Security (v1.20.0: Settings → Security), then every device I'm logged in on is logged out, this one included, and I see the login screen
- Given I log out everywhere, then my Apple ID is unlinked, and this device, if it was known, stays known for my next login
- Given my partner's sessions, then they are unaffected

---

### Importing Data

Getting transaction data into the system. Each person does this solo, on their own time.

**Goal**: My Monarch CSV is in Couplefins, correctly parsed, with no surprises.

**US-IMPORT-1**: As a partner, I want to upload my Monarch CSV so my shared transactions are in the system.

- Given I navigate to Upload, then my name is pre-selected as the uploader
- Given I select a CSV file, when I click Upload, then the file is parsed and transactions are stored
- Given a CSV has already been uploaded for this person + month, when I re-upload, then the previous data is replaced

**US-IMPORT-2**: As a partner, I want to preview what will be imported before committing.

- Given I select a CSV, then I see a table of parsed transactions: classification (personal, shared, spotted, household), split percentages, and counts (new, changed, unchanged, removed)
- Given previously imported transactions in the CSV's date window that the new file no longer contains, then the preview lists them as "removed" — confirming the upload deletes them (v1.7.1)
- Given transactions tagged with my partner's name, then the preview shows them as "spotted" with the beneficiary identified
- Given transactions tagged `household`, then the preview shows them as "household" with no split
- Given my CSV contains rows tagged `couplefins-adjustment` (re-imported adjustment exports), then the preview reports them as skipped and they are not imported (v1.7.1)
- Given the preview, then I can go back and change my file selection

**US-IMPORT-3**: As a partner, I want to know about unmapped categories so I can fix them before or after importing.

- Given my CSV contains categories not mapped to any group, then I see a warning listing them
- Given unmapped categories, then I can still proceed with the upload (fixing in Settings later)

**US-IMPORT-4** (v0.8.x): As a partner, I want to drag-and-drop my CSV and see my upload history.

- Given the Upload page, then I can drag a file onto a drop zone instead of using a file picker
- Given I've uploaded before, then I see a history of past uploads with dates and transaction counts

**US-IMPORT-5** (v1.15.2): As a partner, I want rows from our joint account to import without a payer, so that nobody is charged for money we both funded.

- Given my CSV has rows whose Account label is marked joint, then they import with no payer, as household, outside settlement
- Given the preview, then those rows are classified "Joint"
- Given Alice and Bob both upload exports containing the same joint-account rows, then each row is stored once
- Given my file does not name the joint account, when I upload, then no joint row is removed

---

### Reviewing & Correcting Transactions

Making sure the data is right before settling. This is solo prep work — each person reviews their own transactions and fixes mistakes.

**Goal**: Transactions are correctly classified (personal, shared, spotted, household), correctly split, and correctly tagged. I'm confident the settlement amount and budget totals will be accurate.

**US-REVIEW-1**: As a partner, I want to see all household transactions for a period from both of us.

- Given both partners have uploaded, then I see a combined table of all household transactions from both people — shared, spotted, and household (no split)
- Given each row, then I see: date, merchant, category, who paid, amount, split ratio, each person's share, and classification type
- Given only one person has uploaded, then I see their transactions with a notice about the missing upload

**US-REVIEW-2**: As a partner, I want to find specific transactions quickly.

- Given the transaction table, then I can search by merchant name or text
- Given the transaction table, then I can filter by person, by classification type (shared, spotted, household), or by date range
- Given the transaction table, then I can sort by date, amount, or category

**US-REVIEW-3**: As a partner, I want to fix mistakes — wrong category, wrong split, wrong tag — without re-uploading.

- Given a transaction, then I can edit its category, date, amount, split percentage, or tags
- Given multiple transactions with the same problem, then I can select them and bulk-edit in one action
- Given any edit, then an audit trail records what changed, when, and the previous value

**US-REVIEW-4**: As a partner, I want to see spending broken down by category group.

- Given the transactions page, then I see a per-category-group breakdown
- Given a category group, when I expand it, then I see individual categories and their totals
- Given an unmapped category, then it appears under "Uncategorized"

**US-REVIEW-5** (v0.9.x): As a partner, I want to see transaction classifications correctly after upload.

- Given my CSV contains transactions tagged with my partner's name, then they appear as "spotted" with my partner identified as the beneficiary
- Given a spotted transaction, then I see it marked as 100% owed back to me — it enters settlement but is not a shared budget expense (it's a debt; since v1.7.0, `household=false` and it attributes to the beneficiary's personal spending)
- Given my CSV contains transactions tagged `household`, then they appear as "household" — they count toward the shared budget but don't generate a settlement entry
- Given my CSV contains transactions tagged `shared`, then they enter both settlement (split) and budget

**US-REVIEW-6** (v0.9.x): As a partner, I want to change a transaction's classification after upload.

- Given a transaction, then I can change its type between personal, shared, spotted, and household in the expanded row editor
- Given I change a transaction to spotted, then it enters settlement at 100% reimbursement
- Given I change a transaction to household, then it counts toward the budget but not settlement
- Given I change a transaction to personal, then it exits both settlement and budget (unless the category has `include_personal`)
- Given any classification change, then an audit trail records what changed

**US-REVIEW-7** (v0.9.x): As a partner, I want to filter transactions by classification type.

- Given the transaction table, then I can filter by type: All / Shared / Spotted / Household / Personal
- Given a row in a transfer-kind category (credit card payment, account transfer), then it appears only under All, with a "Transfer" badge, and the header-card totals leave it out (v1.12.1); an income-kind row (paycheck) behaves the same with an "Income" badge (v1.13.3)
- Given the spotted filter, then I see only transactions I fronted for my partner (or they fronted for me)
- Given the household filter, then I see transactions relevant to the couple but not split — shared experiences paid individually
- Given the personal filter, then I see every spending row where my share is positive — my share of household splits, my own personal rows, and what my partner spotted for me — and the "In view" total is the sum of my shares, so it matches Insights and Dashboard "my spending" (v1.13.0). A row where my share is zero (my partner's own `s100` ticket) does not appear

**US-REVIEW-8** (v0.9.x): As a partner, I want to exclude a specific transaction from reconciliation without deleting it.

- Given a transaction, then I can toggle it to "excluded" so it doesn't count toward settlement or budget
- Given an excluded transaction, then it's visually distinct and can be re-included

**US-REVIEW-9** (v1.1.x): As a partner, I want to see and edit transaction notes so I can add context during solo prep.

- Given a transaction with notes imported from Monarch, then I see a `StickyNote` icon in the collapsed row indicating notes exist
- Given I expand the transaction, then I see the notes in a textarea and can edit them
- Given I edit a note and save, then the change is tracked in the audit trail like any other field edit
- Given the transaction table, then I can filter to "Has Notes" via a quick-filter chip to see only annotated transactions

**US-REVIEW-10** (v1.1.x): As a partner, I want to flag transactions for discussion so my partner sees them during our together session.

- Given a transaction I want to discuss, then I can add a "discuss" tag (via the existing tag editor)
- Given a transaction tagged "discuss", then I see a prominent `MessageCircleQuestion` icon in the collapsed row — more eye-catching than the notes icon
- Given the transaction table, then I can filter to "Discuss" via a quick-filter chip that shows a count badge of flagged transactions
- Given I expand a flagged transaction, then I see a "Mark Discussed" button that removes the tag in one click
- Given I mark a transaction as discussed, then the icon disappears and the discuss count decrements

**US-REVIEW-11** (v1.4.x): As a partner, I want to see the full lifecycle of a transaction — when it was imported and by whom, plus any field changes — so I can trust the data during our together session.

- Given I expand a transaction that has never been edited, then I see "Imported by {name} on {date}" as the only history entry
- Given I expand a transaction that has been edited, then I see the import event at the bottom and edits above it, each showing who changed what and when
- Given an edit was made before v1.4.0 (no person tracking), then I see the edit with date and change details but no person name
- Given a transaction whose CSV was re-uploaded, then the import event shows the date of the most recent upload, not the original

---

### Joint Accounts

Rows from an account both partners fund have no payer. They count for the household in full and for each person by their share, and never enter settlement.

**US-JOINT-1** (v1.15.2): As a partner, I want joint rows to show as joint, with each owner's share editable, so that the split reflects whose money it was.

- Given a joint row, then the Transactions page shows a "Joint · {account}" badge instead of a payer
- Given I expand a joint row, then I see an owner-shares editor with two complementary percent inputs; changing one sets the other to the remainder
- Given an owner-shares override, when I reset it, then the row returns to 50/50
- Given a joint row, then the payer split editor is not offered
- Given I set owner shares, when the file is re-imported, then my shares are kept

**US-JOINT-2** (v1.15.2): As a partner, I want deposits into the joint account attributed to whoever made them, so that contributions are tracked per person.

- Given a joint-account credit whose merchant, statement, or notes text names exactly one person, then that person is its depositor on import
- Given text naming no one or both, then the deposit is unassigned and the "Unassigned deposits" chip on Transactions counts it
- Given a joint credit, then I can pick its depositor in the row; the choice persists across re-imports

**US-JOINT-3** (v1.15.3): As a partner, I want to label rows with `<namespace>:<value>` tags that never change the split, so that other tools can group rows without couplefins knowing what the labels mean.

- Given a row tagged `line:mortgage` and `s50`, then its split stays 50
- Given a label whose value holds spaces, `.`, `_`, or `-` (such as `line:home loan`), then it is a label like any other
- Given a row carries a label, from Monarch or added in the app, when I re-import a source that lacks it, then the label stays and the re-import preview does not propose removing it
- Given I want a label gone or renamed, then I remove or rename it in the app's tag editor, since an import never removes one
- Given rows where some carry a `line:` tag, when `GET /reconciliation` or the chat transaction search is called with `tag_prefix=line:`, then only the rows carrying a `line:` tag are returned
- Given a `tag_prefix` that is no namespace (such as `line`), then the API answers 422 and the chat tool returns an error

**US-JOINT-4** (v1.15.3): As a partner, I want joint rows tagged with a pot and a source, so that I can see what is in each pot and whose deposits are still unspent.

- Given joint deposits, payments, and transfers tagged `pot:<name>`, then each pot's balance is the sum of its rows' signed amounts; rows with no pot tag fall in an "Unassigned" pot
- Given deposits tagged `source:own` or `source:gift` (own when absent), then each owner's deposits are shown split into own and gift
- Given an owner's deposits and their share of the joint payments, then their unspent deposits are deposits minus that share
- Given money in with no depositor in a spending category, then it is a refund: it takes each owner's share off their share of payments
- Given a pot-to-pot transfer, then balance moves between the two pots and the transfer is nobody's spending
- Given an excluded joint row, then it counts in no pot balance, deposit, or payment

---

### Understanding Where We Stand

The dashboard is the landing page. It answers "what's going on and what do I need to do?" — differently depending on whether you're in solo prep or sitting down together.

**Goal**: In ten seconds, I know the state of our shared finances and where to go next.

**US-DASH-1**: As a partner opening the app, I want to immediately understand the current state of our shared finances.

- Given I open the app, then I land on the Dashboard
- Given we have transaction data, then I see the current year's balance (with its covered span) and year-to-date summary stats (v1.11.3)
- Given the current year's balance and payments against it, then the settlement card shows what the year charged and what was paid, matching the Settle Up hero for that year (v1.11.3)
- Given no settlement activity this year, then the card says so by name — "{year} is settled" once its charges are covered, "Nothing to settle in {year}" when there were none (v1.11.3)
- Given no transaction data exists, then I see a directional empty state prompting me to upload

**US-DASH-2**: As a partner doing solo prep, I want to know what I need to do before our together session.

- Given the dashboard, then I see whether each person has uploaded for the active month
- Given I haven't uploaded yet, then I can navigate directly to Upload
- Given there are unmapped categories, then I see a warning so I can fix them in Settings

**US-DASH-3**: As a partner sitting down together, I want to get to the right action quickly — settle up, review budget, or finalize.

- Given there's a balance for the year, then the settlement card links directly to Settle Up
- Given the dashboard, then I can navigate to Transactions or Settle Up in one click

**US-DASH-4**: As a partner, I want to see how recent months have gone so I can spot trends and catch unfinished business.

- Given the dashboard, then I see a month history showing spending, settlement status, and finalization state for each month with data
- Given an unfinalized month, then I can tell at a glance it needs attention
- Given a month row, when I click it, then I navigate to the Transactions page for that month

---

### Settling Up

Linking bank transactions to show that the balance has been paid. The payment itself happens outside the app (Venmo, Zelle, cash). Both sides of the transfer appear in each person's uploaded CSV. The couple identifies the matching transactions and marks them as the settlement. Every settlement explicitly records the months it covers as (year, month, amount) portions summing to the settlement amount (v1.11.0) — one portion for the monthly rent transfer, several for a catch-up lump. Coverage is never inferred; a month's balance is its charges' shares net minus the portions allocated to it, and a year is the sum of its months.

**Goal**: The selected year's balance is settled, both people agree on the number, and the transfer transactions are excluded from spending.

**US-SETTLE-1**: As a partner, I want to see who owes whom and link matching bank transactions as the settlement.

- Given the Settle Up page, then I see a hero card with the selected year's balance ("Alice owes Bob $420") (v1.11.0)
- Given both partners have uploaded, then I see matching transfer pairs (e.g., Venmo debit + credit) sorted by amount, searched within the selected year (v1.11.0)
- Given I select a matching pair, when I click "Mark as settlement", then both transactions are linked, excluded from spending, and the selected year's balance updates (v1.11.0)
- Given the app has configurable settlement merchants (Venmo, Zelle, etc. — set in Settings), then candidates are scored by merchant match, amount match, and category
- Given I tag a transaction `settlement` in Monarch before export, then it is automatically excluded on import

**US-SETTLE-2**: As a partner, I want to waive a small balance instead of transferring money.

- Given a remaining balance for the selected year, then I can waive it with a note — the waiver is a month settlement covering that year's months (v1.11.0)
- Given I click waive, then a confirmation dialog states the year and amount before anything is recorded (v1.11.0)
- Given a waived year, then its covered months show as settled (v1.11.0)
- Given the Settle Up page, then the waive card sits at the bottom of the page (v1.11.0)

**US-SETTLE-3**: As a partner, I want to link transactions to an existing settlement after the fact.

- Given a settlement in payment history without linked transactions, then I can open a link dialog and select matching transfers
- Given a settlement with linked transactions, then its row shows how many, and opening it lists each with the option to unlink (v1.14.3)

**US-SETTLE-4**: As a partner, I want to see all past settlements.

- Given the Settle Up page, then Settlement History is a table listing the selected year's payments and waivers chronologically — one row each, stating the months covered, the payer, the date and method, and the amount (v1.14.3)
- Given a settlement in history, then its row names the months its portions cover, collapsing three or more consecutive months to a span; a payment covering several months expands to show the amount allocated to each (v1.14.3)
- Given a settlement, then its portions determine which year lists it — a January transfer portioned to the previous December appears under the old year (v1.11.0)
- Given a mistake, then I can delete a settlement (which unlinks the transactions) — deletion works regardless of month locks

**US-SETTLE-5** (v1.7.5): As a partner, I want to record a partial payment mid-month (like my rent share on the 1st) against the running balance.

> **Superseded (v1.11.0)**: the running balance and FIFO application are gone. A mid-month rent payment is now a settlement with one portion covering the rent month — see US-SETTLE-8 and US-SETTLE-9. Original criteria preserved below for history.

- Given an outstanding balance, when I record a payment of any amount, then it reduces the running balance — no month selection required
- Given a partial payment, then the oldest covered month shows as "partially settled" with the amount still left
- Given a locked month, then I can still record payments — locks freeze a month's transactions, not the ledger

**US-SETTLE-6** (v1.7.5): As a partner, I want one catch-up payment to cover several months.

> **Superseded (v1.11.0)**: a catch-up payment no longer applies FIFO to the oldest open month — it records a portion per covered month at record time. See US-SETTLE-10. Original criteria preserved below for history.

- Given several months carried forward, when I record one payment for the total, then it applies to the oldest month first (FIFO) and each fully covered month shows as settled
- Given a month row on Settle Up, then I can see which payment(s) covered it and when
- Given a payment in history, then its row lists the months it covered (e.g., "Covered Mar + Apr")
- Given a payment larger than the outstanding balance, then the unapplied part is called out and the balance direction reverses

**US-SETTLE-7** (v1.7.5): As a partner, I want the total outstanding view with months as drill-downs.

> **Superseded (v1.11.0)**: the all-time outstanding view is gone from Settle Up — the page answers for one year at a time. The month drill-down survives; see US-SETTLE-11. Original criteria preserved below for history.

- Given the Settle Up page, then the hero shows the cumulative balance across all months with its covered span, and the Dashboard settlement card shows the same total
- Given the Months section, then each month row shows its gross amount and derived status: settled (with the covering payment date), partially settled (with the remainder), or carried forward
- Given a month row, when I click it, then it expands inline to that month's drill-down — audit table, upload status, lock controls, adjustment export — and the URL reflects the month for deep links
- Given nothing outstanding, then I see "All settled!" and the record/waive actions are hidden

**US-SETTLE-8** (v1.11.0): As a partner, I want every settlement to record the months it covers, so payments land where we meant them.

- Given the link-settlement flow, when I mark a transfer as a settlement, then it records a list of (year, month, amount) portions summing to the settlement amount
- Given the link flow, then coverage defaults to one portion at the currently selected month, with a multi-select for catch-ups spanning several months
- Given a settlement recorded without coverage, then it defaults to one portion at its settled-at month
- Given recorded portions, then they are stored at record time and never reallocated — display math is purely additive

**US-SETTLE-9** (v1.11.0): As a partner, I want my monthly rent transfer to settle its rent month directly.

- Given the rent charge (one Check of −$3,000, split 50/50) and both Venmo transfer legs (−$1,500 out, +$1,500 in), when I record the settlement, then both legs are linked and excluded from spending, and the settlement carries one portion: $1,500 covering the rent month
- Given the recorded portion, then the rent month's balance drops by $1,500 — the counterparty's exact half of the rent charge
- Given rent is settled this way, then the month's remaining balance reflects only its other charges — even when that residual runs in the payer's favor, which is the normal state

**US-SETTLE-10** (v1.11.0): As a partner, I want one catch-up lump to settle the months we're behind on.

- Given several unsettled months, when I record one payment covering Jan/Feb/Mar, then it is split into one portion per covered month at record time — each covered month brought to zero, any surplus landing on the newest covered month — and the portions are stored
- Given covered months that run in opposite directions, when I pay the net of the span, then every covered month settles: the months owed to me take negative portions, and the signed portions still sum to the payment (v1.14.1)
- Given covered months whose residuals have swung toward the payer (rent already settled directly), then the lump's portions settle each covered month's net, whichever direction it runs
- Given a payment smaller than its covered span's net, when I record it, then the oldest covered months are paid first and the newest are left standing — no month is reported settled that was not paid, and none swings against me (v1.14.2)
- Given a January payment with a portion covering the previous December, then that portion counts toward the old year

**US-SETTLE-11** (v1.11.0): As a partner, I want the Settle Up page to answer for one year at a time.

- Given the Settle Up page, then a year selector drives every figure — the hero shows the selected year's balance plus what the year charged and what was paid, and no all-time figure appears anywhere on the page
- Given the Months list, then each row shows its balance as a bare amount — the person is named only when a month runs against the year's direction
- Given a month row and its drill-down Summary, then both state the same figure
- Given every number on the page, then it arrives precomputed and direction-resolved from the backend — the UI does no arithmetic

---

### Tracking the Budget

Are we on track for the month and the year? The couple reviews this together.

**Goal**: We know which category groups are over budget and can adjust our spending before it gets worse.

**US-BUDGET-1**: As a partner, I want to set monthly budgets per category group.

- Given the Budget page for a month, then I see category groups with budget amounts (or empty if none set)
- Given I set a budget amount for a group, when I save, then it persists for that specific month
- Given I change a budget for one month, then other months are unaffected
- Given I delete a budget for a group, then it's removed for this month only

**US-BUDGET-2**: As a partner, I want to see spending vs budget for the current month and year-to-date.

- Given the Budget page with no month in the URL, then it opens on the latest month with household spending, the same month Insights does — the current month when there is none (v1.14.2)
- Given the Budget page, then I can toggle between Monthly and YTD views
- Given either view, then I see per-group: budget amount, actual spending, and a health indicator
- Given a group approaching or over budget, then the indicator communicates urgency without alarm (teal → amber → coral)
- Given YTD view, then the YTD budget is the sum of individual monthly budgets (not a cascading amount)
- Given a month with no budget set, then that month contributes $0 to the YTD budget total
- Given YTD view and a group is budgeted in some months but not others, then I see an informational note like "3 of 4 months budgeted" — a fact, not a warning

**US-BUDGET-3**: As a partner, I want to see a grand total so I know our overall position.

- Given either view, then I see a total row summing all groups

**US-BUDGET-4** (v0.9.x): As a partner, I want certain categories to include personal spending so we see total spending across both of us.

- Given the Settings page (category management), then I can toggle "Include personal spending" per category (v1.20.0: Budget → Category Groups)
- Given a category with personal spending included, then its budget totals reflect all transactions — household and personal
- Given a category without the toggle, then only household transactions count (tagged `shared`, `household`, or person-name)
- Given the toggle, then settlement math is unaffected — only budget reporting changes

**US-BUDGET-5** (v0.7.x): As a partner, I want to see spending trends over time so we can have data-driven conversations.

- Given the Budget or a dedicated Insights page, then I see line/area charts of monthly spending per category group across the year *(superseded in part by US-INSIGHTS-3, v1.13.2: one stacked monthly chart plus a per-group trend line in the group table)*
- Given a chart, then I can toggle category groups on/off to focus on specific areas *(superseded by US-INSIGHTS-2's drill-down, v1.13.2)*
- Given a chart, then I can see budget limit lines overlaid to spot when we crossed thresholds *(superseded, v1.13.2: budget-versus-actual lives on the Budget page only)*
- Given a year-over-year mode, then I can compare this year's spending trajectory to last year's

**US-BUDGET-6** (v1.3.x): As a partner, I want to copy budgets from a previous month so I don't re-enter them every month.

- Given I open the Budget page for a month with no budgets, and a previous month has budgets, then I see a "Copy budgets from [source month]" card — the source is the most recent month with budgets, not necessarily the immediately previous month
- Given I click copy, then all household budgets plus my personal budgets from the source month are created for this month (my partner's personal budgets are theirs to copy)
- Given I've already set some budgets for this month, then only missing groups are copied (no overwrites)
- Given no previous month has any budgets, then I see the "Add your first budget" empty state instead
- Given the copy succeeds, then the budgets appear immediately — the transition from empty to populated IS the feedback
- Given the copy fails (network error), then I see an error message and the empty state remains unchanged

**US-BUDGET-7** (v1.3.x): As a partner, I want household and personal budgets to be completely separate views.

- Given I toggle to "Household" scope, then I see only household budgets — personal budgets are not visible
- Given I toggle to "My Budget" scope, then I see only my personal budgets — household budgets are not visible
- Given a category group has `include_personal` categories, then the household budget's spending and average hint include personal transactions, with a "(incl. personal)" indicator so I set the target appropriately
- Given "My Budget", then a household row where my share is $0 (my partner's own ticket, tagged household) does not appear at all, and a refund reduces the month's spending and the average hint (v1.12.2)

**US-BUDGET-8** (v1.3.x): As a partner, I want to see budget lines on spending trend charts.

*(Superseded in v1.13.2: the Insights redesign dropped the budget overlay; the Budget page owns budget versus actual. Criteria kept for history.)*

- Given the Insights page spending trends, then I see a dashed line showing the budget amount per month overlaid on each group's spending chart
- Given my budget changed between months, then the overlay reflects the actual budget for each month
- Given a group with no budget, then no overlay line is shown

**US-BUDGET-9** (v1.3.x): As a partner, I want the empty-month Budget page to give me useful context while I decide what to do.

- Given a month with no budgets, then the scope toggle and month picker remain usable (no full-page blocker)
- Given a month with spending but no budgets, then I see unbudgeted group spending below the copy card (US-BUDGET-6) — context for setting amounts
- Given the budget overview is still loading, then I see a skeleton (not a premature empty state that flickers into a copy card)

**US-BUDGET-10** (v1.3.x): As a partner reviewing a past month, I want to set up next month's budgets while I'm already here.

- Given I'm viewing a past month's budget (e.g., March in April), and the next month has no budgets, then I see a subtle prompt near the month picker: "Set up [next month] budgets?"
- Given I click the prompt, then the month picker advances to the next month, showing the empty-month experience (copy card or add-first-budget)
- Given the next month already has budgets, then no prompt is shown

---

**US-BUDGET-11** (v1.12.x): As a partner, I want Insights to show either the household's spending or my own, so I can see where *my* money went without the numbers being inflated by my partner's share.

- Given the Insights page, then I see a Household / My Spending toggle that defaults to Household and lives in the URL (`?scope=personal`), like Budget's
- Given Household scope, then every number is unchanged from before: household rows at their full amount
- Given My Spending scope, then every number (headline, flow, slices, group table, notable list, YoY overlay) is my share of household rows + my personal rows + what my partner spotted for me — the same rule as Budget's "My Budget" and the Dashboard's "My spending"
- Given My Spending scope, then my partner's personal rows, rows I spotted for them, and household rows where my share is $0 do not appear at all
- Given My Spending scope, then the budget overlay lines are my personal budgets, not the household budgets *(superseded, v1.13.2: no budget overlay on Insights)*
- Given My Spending scope, then the "Who's paying" section (who fronted the household money, settlement trend) is hidden — it has no "my" reading *(superseded, v1.13.2: the section is gone; the flow's left column shows my sources instead, see US-INSIGHTS-2)*
- Given both partners view My Spending for the same month, then their totals add up to the Household total for that month, to the cent
- Given a refund in either scope, then it reduces that month's spending rather than being ignored — the same signed-amount rule Budget and the Dashboard use (v1.12.2)
- Given a "View transactions" link in My Spending scope, then Transactions opens with `scope=personal` and its "In view" total equals the Insights figure it came from (v1.13.0; see US-REVIEW-7)

### Understanding Spending (Insights)

The Insights page is the together-session's "where did the money go?" view. One dataset — spending flow cells of (source, group, category) under the page's lens — drives every chart, and every figure on the page opens the Transactions list that sums to it.

**US-INSIGHTS-1** (v1.13.x): As a partner, I want the Insights view I am looking at to live in the URL, so I can share it and come back to it.

- Given the Insights page, then `year`, `month`, `scope`, `period` (month | ytd), `chart` (flow | donut | bars), and `by` (group | category | merchant) are URL params with sensible defaults, and defaults are omitted from the URL
- Given no `year` in the URL, then the page opens on the latest month with household spending — the same month Settle Up and Transactions anchor on — and on the current month when there is none; the month picker sits inert until that month is known, and picking a month writes it to the URL (v1.14.2)
- Given I follow a link from the page and press Back, then I return to the same view
- Given I click a bar in the monthly chart, then that month becomes the selected month, the same as picking it in the month picker

**US-INSIGHTS-2** (v1.13.x): As a partner, I want to see where the period's money went, as a flow, a donut, or bars, and open the transactions behind any part of it.

- Given the Flow view, then I see a Sankey from sources (who paid in Household scope; my share of household / my personal / what my partner paid for me in My Spending) through category groups to categories, largest first
- Given a group with more than four categories, then only the top four or any category over 3% of the period stay as nodes and the rest fold into "Everything else (n)"; a single leftover is never folded
- Given the Donut or Bars view, then I can show the period by group, by category, or by merchant; at most eight slices are drawn and the rest fold into "Everything else (n)"
- Given the legend table beside the donut, then each row shows a swatch, name, amount, and share; a group row drills into its categories with an "All groups › Group" breadcrumb; an "Everything else" row expands to list what it folds
- Given any node, slice, bar, or legend row, then clicking it opens Transactions for the period and scope filtered to exactly that row's categories (`cat=` names), payer (`payer=`), or merchant (`q=`), so the list total equals the figure clicked
- Given a category whose net for the period is a refund, then the flow leaves it out and says so in a footnote; the group table still counts it
- Given a month with no spending inside a year that has some, then the section says so instead of showing an empty chart

**US-INSIGHTS-3** (v1.13.x): As a partner, I want to see spending over time and how each group is trending.

- Given the Spending over time section, then I see one stacked bar per month of the year, one segment per group in the group's stable color, the selected month at full strength, and the prior year's monthly total as a dotted line when it exists
- Given the group table beneath it, then each group shows a small trend line (this year solid, last year dashed), the period amount, share, change (vs the 3-month average for a month, vs the same span last year for year to date), and transaction count
- Given a group row, then it expands to its categories with amounts and counts, and the group and every category link to their transactions

**US-INSIGHTS-4** (v1.13.x): As a partner, I want the page to tell me what moved this month.

- Given a month period, then a "Notable" list names the biggest category increase and decrease against the 3-month average, up to two categories that are new this month, any group that has moved the same way three or more months in a row, and a category that netted a refund — at most five lines, each a link
- Given year to date, then the section is hidden

**US-INSIGHTS-5** (v1.13.x): As a partner, I want the headline number to answer "how are we doing?" in one glance.

- Given the headline, then I see the period total with a one-line comparison ("$212 more than January"; for January, December of the prior year; for year to date, the same span last year) and the year's months as small bars
- *(Superseded 2026-09-05: the average, top group, and largest transaction tiles were dropped as noise; the flow and the group table already answer those.)*

### Closing the Month

Finalization and export happen together at the end of the together session. Once a month is closed, it shouldn't shift.

**Goal**: The month is locked, both Monarch accounts are updated, and we can move on.

**US-CLOSE-1**: As a partner, I want to finalize a month once we agree the numbers are right.

- Given a month's drill-down on the Settle Up page, then I see a "Lock Month" button
- Given missing uploads, an unsettled balance, or unmapped categories, then I see inline warnings on the finalization banner — advisory, not blocking (v1.3.3; the balance warning shows the locked month's year balance since v1.10.0)
- Given all pre-finalization checks pass, then no warnings are shown
- Given I finalize, then the month is locked — uploads and edits for that month are rejected; settlements covering the month can still be recorded (v1.11.0)
- Given a skipped month with an unsettled balance, then I can still lock it — locking freezes transactions, not the balance
- Given a finalized month, then I can un-finalize with confirmation if we discover a mistake

**US-CLOSE-2**: As a partner, I want to export adjustment CSVs so each person's Monarch account reflects their true share.

- Given the Transactions page, then I see a "Download Adjustments" button per person
- Given I click download, then I receive a CSV formatted for Monarch import
- Given I want to check first, then I can preview the adjustment rows before downloading
- Given I have no adjustment account configured, then the button is disabled with an explanation

---

### Configuring the App

Setup and maintenance tasks that happen occasionally, not monthly.

**US-CONFIG-1**: As a partner, I want to manage category-to-group mappings so new Monarch categories get assigned correctly.

- Given the Settings page, then I see category groups with their mapped categories (v1.20.0: on the Budget page, under Category Groups)
- Given a new category appears after upload, then I can assign it to a group
- Given an existing mapping, then I can move a category to a different group

**US-CONFIG-2**: As a partner, I want to configure my Monarch adjustment account name for CSV export.

- Given the Settings page, then I see a field for each person's adjustment account name
- Given I enter an account name, when I save, then it persists and is used in CSV exports

**US-CONFIG-3**: As a partner, I want to select my preferred theme.

- Given the Settings page (or sidebar toggle), then I can choose: System, Light, or Dark
- Given I select a theme, then it applies immediately and persists across sessions

**US-CONFIG-4** (v1.2.2): As a partner, I want to configure which merchants we use for settlement payments so the app can find matching transactions.

- Given the Settings page, then I see a "Settlement merchants" section with configured merchants (seeded with Venmo, Zelle, Cash App) (v1.20.0: on the Upload page)
- Given I add a merchant (name + pattern), then it appears in the list and is used for candidate matching on the Settle Up page
- Given I delete a merchant, then it's no longer used for matching
- Given I record a settlement, then the method dropdown is populated from configured merchants (plus "Other" as a freeform fallback)

---

**US-ACCOUNT-1** (v1.15.2): As a partner, I want to mark a Monarch account as joint, so that its rows stop being either of our personal spending.

- Given Settings → Accounts, then I see each account label seen in uploads and whether it is joint (v1.20.0: Upload → Accounts)
- Given I mark a label joint, then a joint account is created and rows both of us already imported under that label lose their payer, default to 50/50 shares (a hand-set split is carried into the owner shares), and leave settlement
- Given both of us imported the same joint row, then after marking they collapse to one row (the older upload's is kept)
- Given I unmark a joint account, then its rows return to the uploader who imported them, by upload provenance
- Given an affected month is finalized, then marking or unmarking is refused

**US-CONFIG-5** (v1.12.x): As a partner, I want credit card payments and account transfers to stop counting as spending, because the purchases they pay for were already counted.

- Given Settings → Category Groups (v1.20.0: Budget → Category Groups), then each group shows whether it counts as Spending or is a Transfer, and I can switch it; a Transfer group shows a "Transfer" pill and the caption "Excluded from spending, budgets, and settlement"
- Given a Transfer group, then none of its rows appear in Budget, Dashboard, Insights, or reconciliation totals, in any scope, and both legs of a card payment are excluded
- Given a Transfer group, then it has no Budget row, adding a budget to it is rejected, and a group that still has budgets cannot be switched to Transfer
- Given the seeded "Transfer" group (Transfer, Credit Card Payment, Balance Adjustment), then it is a Transfer group on deploy without a settings visit
- Given a Transfer row on the Transactions page, then it is listed under All with a "Transfer" badge and left out of the In view total; Household / Personal / Spotted omit it
- Given a Venmo leg categorized as a transfer, then Settle Up still offers it as a settlement candidate
- Given a transfer that is really an expense, then I change that row's category to a spending category in the editor, as today
- Given Settings → Category Groups (v1.20.0: Budget → Category Groups), then a group can also count as Income (paychecks, dividends); an Income group shows an "Income" pill and the same caption, its rows are excluded from spending, budgets, and settlement in every scope, and the seeded "Income" group is Income on deploy (v1.13.3)
- Given an Income row on the Transactions page, then it is listed under All with an "Income" badge, left out of the In view total, and never enters My Spending as a negative expense (v1.13.3)

### The House

The co-owned home on its own page. Every figure is computed in Python and served by one endpoint; the browser does no arithmetic. Until the data behind each section is built (v1.15.2–v1.15.7), the figures are examples for Alice and Bob. (v1.20.0: the House page is the Ownership page, at `/ownership`, in the Money tier; "House →" below names its sections.)

**US-HOUSE-1** (v1.15.1): As a co-owner, I want a House page in the app's navigation, so that I can open the home's finances from anywhere.

- Given the desktop sidebar, then House appears after Insights (v1.20.0: Ownership, in the Money tier, after Insights)
- Given a phone, then the bottom bar still has five tabs and House is in the More sheet (v1.20.0: four tabs and More; Ownership is in the More sheet)
- Given I open `/house`, then the page loads with all six sections (v1.20.0: `/ownership`, with Plan by area and House setup after them; `/house` lands where any unknown path does)

**US-HOUSE-2** (v1.15.1): As a co-owner, I want to see what each of us has put in, so that I know where we each stand.

- Given the Put in section, then each owner's total to date is shown by kind: closing, loan interest, loan principal, property tax, insurance, repairs, agreed work
- Given the Put in section, then each owner's deposits not yet spent are shown beside those totals
- Given a joint account exists (v1.15.3), then Put in, "Deposits not yet spent" included, stays example figures until v1.15.4; each owner's real deposits show under Set aside (US-HOUSE-6)
- Given the home's asset exists (v1.15.4), then Put in shows each owner's real totals by kind, computed from `share:` tags and recorded credits (US-HOUSE-10)

**US-HOUSE-3** (v1.15.1): As a co-owner, I want to see each owner's share of the home, now and over time, so that I know how ownership has moved.

- Given the Shares section, then each owner's capital account and percentage now are shown
- Given the Shares section, then a chart plots both owners' shares over time
- Given the home's asset exists (v1.15.4), then the capital accounts, percentages, and chart are real, computed from `share:` tags and recorded credits (US-HOUSE-10)

**US-HOUSE-4** (v1.15.1): As a co-owner, I want to see the loans on the home, so that I know what is owed and who pays what.

- Given the Loans section, then each loan shows its balance, rate, payment, and next due date
- Given a loan, then each owner's part of the payment is shown
- Given the home's asset exists (v1.15.5), then the Loans section shows real loans and balances (US-HOUSE-12)

**US-HOUSE-5** (v1.15.1): As a co-owner, I want to see upcoming obligations and which bucket pays each, so that nothing is paid late.

- Given the Upcoming section, then each obligation shows its due date, late date, and the bucket that pays it
- Given a bucket that won't cover an obligation once the earlier obligations it pays are taken out, then that obligation carries a visible shortfall flag for the part the bucket can't cover
- Given the home's asset exists (v1.15.5), then Upcoming lists the real unpaid obligations in due order (US-HOUSE-13)

**US-HOUSE-6** (v1.15.1): As a co-owner, I want each bucket beside the balance last entered from the bank, so that I can see whether the books match the bank.

- Given the Set aside section, then each bucket shows its balance, the balance last entered from the bank, and the difference
- Given a joint account exists (v1.15.3), then Set aside lists the real pots from `pot:` tags and is no longer marked example; the bank balance beside each stays empty until House settings (v1.15.4)
- Given joint rows with no pot tag, then their bucket is listed last, muted, and marked "no pot tag"
- Given a joint account exists (v1.15.3), then a Deposits table under the buckets shows each owner's own deposits, gift deposits, share of payments, and unspent deposits

**US-HOUSE-7** (v1.15.1): As a co-owner, I want the joint accounts' latest activity, so that I can see what just moved.

- Given the Recent activity section, then the joint accounts' latest rows show date, account, who, kind, budget line, amount, and each owner's share
- Given a joint account has rows, then they appear here and the section is no longer marked example (v1.15.2)

**US-HOUSE-8** (v1.15.1): As a co-owner, I want to know when the House figures are examples, so that I never mistake them for real ones.

- Given the endpoint reports example data, then the page shows a notice that the figures are examples until the data behind each section is built
- Given the endpoint reports real data, then the notice is gone
- Given any figure on the page, then it comes precomputed from the endpoint; nothing is computed in the browser
- Given the asset exists (v1.15.4), then Put in and Shares are real and no longer marked example; Loans and Upcoming stay examples until v1.15.5
- Given the asset exists (v1.15.5), then every section is real and the example notice is gone; the example figures remain only for a couple with no asset (removed in v1.15.7)

**US-HOUSE-9** (v1.15.4): As a co-owner, I want to set up the home in Settings, so that the House page knows what counts toward our shares.

- Given no asset exists, then the House page says to set it up in Settings → House (v1.20.0: the Ownership page links to its own House setup section)
- Given the Settings → House form (v1.20.0: Ownership → House setup), when I save the home's name, the contribution kinds that qualify, the necessary-repair threshold, and the bank balance last read from the bank with its date, then they persist and the House page uses them
- Given an asset exists, then saving again updates it; there is one asset per couple

**US-HOUSE-10** (v1.15.4): As a co-owner, I want to tag a row `share:<kind>` and see each owner's capital and share percentage, so that ownership follows what each of us put in.

- Given a row tagged `share:<kind>` (closing, loan-interest, loan-principal, property-tax, insurance, repair, agreed-work) whose kind qualifies, then each owner is credited with their share of it; a personal `s100` or `household` row credits the payer in full
- Given the credits, then the shares are each owner's capital divided by both totals, to 0.1, and sum to 100
- Given a row with `share:none`, no `share:` tag, or a 50/50 utility bill with no tag, then it adds nothing
- Given a `share:repair` row below the repair threshold, then it adds nothing; at or above it, it credits
- Given a kind the asset does not list as qualifying, then its rows add nothing
- Given any month, then its capital is the credits through that month, which the Shares chart plots
- Given a row that is excluded, a settlement leg, or in a transfer-kind category, then a `share:` tag still credits it; the tag is the only lever
- Given a refund (positive amount) tagged `share:<kind>`, then it reduces the credit. Assumption: the owners have not decided whether refunds reduce credits; reversible

**US-HOUSE-11** (v1.15.4): As a co-owner, I want to record a contribution that never passed through an imported account, so that closing through escrow or an early premium still counts.

- Given House → Record a credit, when I enter the date, amount, owner split, kind, description, a document reference, and an account name (default "Escrow"), then the credit appears in the shares
- Given a missed payment one owner covered for both, when I record it as a credit with owner shares 100/0, then the whole amount credits the owner who covered it
- Given an account name that is a Monarch account's label, when I record a credit to it, then it is refused; the hand-entered account's name must not be a Monarch account label
- Given the hand-entered account in Settings → Accounts, then it shows as joint and cannot be unmarked (v1.20.0: Upload → Accounts)
- Given a recorded credit, when I delete it, then the credit is gone from the shares
- Given a recorded credit, then it never enters settlement or budgets and does not appear in Upload history
- Given a payment already in an owner's Monarch import, then I tag it there instead of entering it twice

**US-HOUSE-12** (v1.15.5): As a co-owner, I want to record the home's loans and see each balance match the servicer's statement, so that I know what is owed.

- Given House → Loans, when I record a loan with its name, lender, kind (interest-only, `interest_only`, or amortizing, `amortizing`), principal, annual rate, scheduled payment, term, first due date, and a statement balance with its date, then it appears with that balance
- Given a payment row tagged `loan:<slug>` (the slug derives from the loan's name) and dated after the statement date, then the loan's balance falls by the principal part of the payment
- Given a linked payment also tagged `share:loan-principal`, then all of it is principal, on either kind of loan
- Given an interest-only loan, then any other linked payment is all interest
- Given an amortizing loan, then any other linked payment splits into interest (balance x rate / 12, to the cent) and principal (the rest), and the balance matches the servicer's next statement, extra principal payments included
- Given a loan, then each owner's part of a payment follows their shares of the most recent linked payment, and is 50/50 before the first one
- Given a refinance, when I replace the loan with a new one, then the old loan closes, points to its replacement, and keeps its history
- Given a loan I no longer carry, when I close it on any date (before its first due date too), then it leaves the active loans and keeps its history
- Given a loan closed or replaced, then its unpaid payment obligations due after the closing date are deleted, with any pot or notes edited on them
- Given a loan, then its terms cannot be edited; a typo on a fresh loan is fixed by deleting and re-creating it, and delete is refused once payments or obligations exist, or once the loan has replaced another
- Given an open loan, then its next due date is its earliest unpaid payment obligation, else its first scheduled date this month or later with no obligation; none once its term has run out with nothing unpaid
- Given a new statement balance and date, when I enter it, then the balance re-anchors there and earlier payments no longer count

**US-HOUSE-13** (v1.15.5): As a co-owner, I want to record what comes due and see which is paid, due, or late, so that nothing is paid late.

- Given House → Upcoming, when I record an obligation (property-tax installment, insurance renewal, loan payment, or other bill) with its amount, due date, a later delinquency date where one exists, and the pot or account that pays it, then it appears in due order
- Given an amount not yet billed, when I mark it an estimate, then it shows as an estimate until I update it with the bill's amount, which replaces the estimate
- Given an unpaid obligation, when I choose "Mark paid", then money-out rows near its due date and amount, or tagged with its loan, are offered as candidates, and linking one makes its status paid
- Given a row that already pays another obligation, then it is not offered, and linking it is refused; so is a row that is money in
- Given the row that paid an obligation is removed by a re-import or deleted, then the obligation is unpaid again and the removal warns
- Given an unpaid obligation past its delinquency date (its due date when there is none), then its status is late; otherwise it is due
- Given a pot that cannot cover an obligation once the earlier obligations it pays are taken out, in due order, then the obligation shows the shortfall
- Given a loan, when I choose "Add the next N payments", then its monthly payments are generated from its terms as obligations, from the first day of this month and after its latest payment obligation, skipping months that already have one
- Given an obligation linked to its payment this month, then it leaves Upcoming

**US-HOUSE-14** (v1.21.0): As a partner, I want to mark a purchase on my own card that our joint account should pay for, so that it counts once and neither of us owes the other for it.

- Given a purchase tagged `joint` in Monarch, when I upload my export, then it counts as household spending once, half in each person's own spending, and Settle Up doesn't change, whatever other tags it has
- Given the joint account pays my card or pays me, when that joint row carries `repays:<my name>`, then what the joint account owes me goes down and spending doesn't change
- Given a refund tagged `joint`, then both the spending and what the joint account owes me go down
- Given Ownership, then "The joint account owes" shows for each of us what we paid, what was paid back, and what is still owed, below zero when it paid back too much
- Given those figures, when I open a person's rows, then I see each purchase, refund, and payback behind them, newest first, with its notes
- Given a joint payment that may pay one of us back but doesn't say whom, then Ownership flags it
- Given either partner's assistant, when it asks how joint-account paybacks work, then it gets the text of `docs/advances.md`
- Given a purchase tagged `joint` whose category is a transfer or income, when I preview the upload, then a warning lists it, since it is then neither spending nor owed
- Given a row in the app, when I add the `joint` tag, then it leaves Settle Up; a payer split on it is refused until I remove the tag, and the Transactions page says the joint account pays
- Given a `repays:` label that names neither of us, when I add it in the app, then it is refused

### The Work Tracker (v1.17.5; Home from v1.20.0)

Shared household work on its own pages: projects, the tasks under them, decisions with options, what blocks what, who does each job, where it happens, and what matters most right now. Both partners change it on the Work pages and agents change it through their own endpoint; every change records who, why, and from what source. **Proposed, pending the maintainer's confirmation**: each criterion is checked by `web/e2e/home.spec.ts` (v1.20.0; `work.spec.ts` before) at phone width (390x844) and laptop width (1280x800), or by a component test where marked (v1.20.2: the Home specs run at laptop (1440x900) and wide (1920x1080) width; the phone has its own spec).

**US-WORK-1** (v1.17.5): As a partner, I want a Work page with the first view, so that I see on one screen what needs me, what to decide, and where each project stands, and finish small things there.

> **Superseded (v1.20.x)**: replaced by US-HOME-1 (two tiers and the menu), US-HOME-3 (fast pages), US-HOME-4 and US-HOME-5 (the table and the panel), and US-HOME-6 (Home opens on the phases). Original criteria preserved below for history.

- Given the app, then Work appears in the sidebar and in the phone's More sheet, and Home leads with a Work entry, linked to `/work`, that counts what needs me and shows the line that leads Needs you ("Nothing needs you" when none does) (v1.19.1: always; the closed state is gone) (v1.20.0: Work is the Home tier, chosen with the Money | Home switch; the Dashboard's Home entry links to `/home`)
- Given I open `/work` (v1.20.0: `/work` is `/home`), then it leads with Needs you: the tasks that need me now, then Proposed items for me to say yes or no to; five lines show, and "Show N more" opens the rest. A task needs me when I own it (or its project, when it has no owner of its own) or its doer stands for me, and a date of it passed or its start, finish, or firm due is within 14 days (or its firm due is within its lead time); a wait due to be chased (past its expect-by, or two weeks after it was asked with no expect-by) needs whoever asked, else the owner
- Given ready or underway work with no date near, then it is not in Needs you and shows under its project; the Home count, the daily notice's Needs you, and its phone list read the same rule, so they agree
- Given an item in Needs you or To decide, then it is in no later section (Waiting on others, Firm dues): each item shows once
- Given Needs you, then To decide follows: open decisions I can make now, ordered by how many tasks wait on each; one I decide alone shows as a line, a shared one where Bob has chosen shows "Your move", other shared ones sit behind one "Ours to decide (n)" line, and ones that wait on other items are a count
- Given To decide, then Projects follows: every open project with its status, its forecast (or "Not known" with its reason), and, once a task is done, a bar of its tasks done (a project with none done shows no bar, since closed work may not have been imported); my newest priority list (else the newest by anyone) orders them step by step and the rest follow, underway first, then by forecast; with no list, a new project still shows, and "Add a project" sits in this section (v1.20.0: no written list; projects follow phase, then priority (must, should, could, won't), then underway first, then forecast, and a project with no phase or priority comes after those with one)
- Given a line, then it names what it waits on ("After: Buy posts", linked to that item, and "Waits on Oak Fence Co, asked Dec 1", in the same words on every page, flag, and notice) and shows a state only where its section does not already say it (coral for Late only)
- Given a task whose firm due passed, then it reads Late with a flag that names the date ("Firm due Dec 3 passed. Done, or what now?") even when it is on hold, blocked, or waiting, and its line still says what it waits on
- Given Done projects, then one line under Projects, "Finished and agreed (n)", opens them, each with when it was closed (when known) and how many decisions and tasks it holds, linked to its page; with none, the line is absent
- Given a flagged line, then it names the date that passed and the next step ("Finish date Nov 27 passed. Still on? New date?"), in the same words as the project page and the daily notice; a started date never raises it
- Given open items (not settled history: no decided or final decision, no chosen option) whose statuses came from the import and were not changed since, then the page says so in one line ("40 statuses come from the import of Dec 11, not yet checked") instead of on each line; a line names who set its status only when that was the other person or an agent ("checker · photo · Dec 9")
- Given a section with nothing in it, then it is not shown and one closing line names it ("None recorded: waits on others, firm dues.")
- Given one of my open tasks on the first view, when I tap Done, then it is done at once and the page offers Undo; when I tap Undo while it is still done, then the status it had before comes back, even when something else changed it since (v1.19.0; before, such an undo was held for me with both values)
- Given no priority list, then one line says so with "Write one"; given a list, then the line names its writer and date with "Write a new list" (v1.20.0: priority lists are gone, and so is this line)
- Given any Work page, then no item ref appears on it
- Given agent changes on my items, then the page counts them and links to the review page (v1.19.0: nothing is held, so there is no held count)
- Given a capture from my daily notice (v1.17.8), when I file it as a new task under a project or onto an existing item, then it leaves Captured and the item's history shows its words; an agent acting for me may file it too, and its new item lands open (v1.19.0; Proposed before)
- Given Bob has open captures (v1.17.8), then my Captured section folds them behind one line ("2 of Bob's to file") that opens to the list, each marked "Bob's"; when I file or dismiss one as I do my own, then the record names me as the writer and "Captured by Bob on the daily notice" with its date as the source
- Given I filed or dismissed one of Bob's captures in the last 7 days (v1.17.8), then both our Captured sections show it with what was done ("Alice filed it onto Buy posts") and Undo; when either of us taps Undo, then the capture goes back to Bob's Captured list in one write, and a task the filing made is dropped
- Given an agent acting for me (v1.17.8), then it reads and files only my captures; Bob's are refused to it

**US-WORK-2** (v1.17.5): As a partner, I want to write a priority list in my own words, so that the first view follows what matters to me now.

> **Superseded (v1.20.0)**: written priority lists are gone; a project's phase and priority order the projects (see US-WORK-11). Original criteria preserved below for history.

- Given the first view, when I choose "Write a new list", then the form starts from the shown steps; each step is my own words and may name projects
- Given I save a new list, then it replaces the shown one at once: its steps head the Projects section with the projects each names, and the line above names me and the date

**US-WORK-3** (v1.17.5): As a partner, I want a page for each project, so that I can follow it without asking the other what it stands at.

> **Superseded (v1.20.x)**: replaced by US-HOME-4 and US-HOME-5 (a task as a table row, and the record in a panel or on its own page) and US-HOME-8 (editing in place). Original criteria preserved below for history.

- Given `/work/projects/:id`, then it leads with the project's line as the first view words it (status, forecast or "Not known" with its reason, and a bar of tasks done once one is), then its owner and target (v1.20.0: `/work/projects/:id` is `/home/projects/:id`)
- Given the work under it, then it shows in groups: Next (proposals, open decisions, and tasks to move now, in the first view's order), Waiting (blocked, waiting on a party, on hold, or waiting on the other's confirmation), and what is settled, folded behind one line with its count; options and work behind a pending choice show on their decision's page
- Given an open row, then it shows its title, Done on an open task, and one line: its dates, what it comes after, and its ask; a task's title opens it in place to the facts that add to the line (who, where, dates with their sources), its notes, its actions (Change, Dates, Blockers and places), and its history (v1.19.3)
- Given a settled row, then it is its title and one line, "Dropped Dec 14" or "Cedar · Decided Dec 9", with no wait, blocker, or state pill, and no day when only the import settled it; a settled task opens to the reason someone gave, its notes, Change, and its history (v1.19.3)
- Given any row of the page, then it does not name the agent that changed it: the history does (v1.19.3)
- Given a decision in the list, then it links to its decision page
- Given the page, or an opened task, then its history waits behind a tap; it lists what each write did in plain words ("Dropped", "Now waits on Oak Fence Co, asked Dec 1"), newest first, with why, who ("Alice's agent" for an agent acting for her), and the source; a new item reads "Added" with no list of its fields (v1.19.3)
- Given agent changes in a history, then one note at its foot names their tokens and what each agent calls itself; a source the entry above names, and a reason the app filled in, are left out; an undone or withdrawn change says so (v1.19.3)
- Given a project with no cost lines, then the page has no Costs card (v1.19.3)

**US-WORK-4** (v1.17.5): As a partner, I want a page for each decision, so that I can see the options and record a choice.

- Given `/work/decisions/:id`, then it leads with the question, its decide-by, who decides, and what we know, then its options as cards headed "Choose one" or "Choose any", each with the work it turns on and the fallback marked (v1.20.0: `/work/decisions/:id` is `/home/decisions/:id`) (v1.20.2: the options are a list, each with its work under it, picked by a radio button or a check box, and "Pick" is one of the decision's fields; the page draws no tree of the options and their work, since the list already shows both)
- Given a decision, then it shows one date, its decide-by, and the same date on every page: the earliest of its own date, its firm due, and what the work after it needs (component test)
- Given a decision, then it offers one action at a time: Yes and No while it is Proposed, "Record a choice" while it is open, "Confirm" when the other chose; changing it, adding an option, and reopening it wait in More (v1.20.2: "Record a choice" reads "Choose", and stays off until an option is picked) (v1.20.4: More has neither Change nor Add option: each field changes where it is read, and an open decision's options end in an "Add option" row)
- Given I pick an option card (one, or any for a pick-any decision), choose "Record a choice", and write a why, when I record the choice, then the chosen option's work turns on and the other options and their work drop, in one write
- Given a choice is recorded, then the decision's history shows the chooser and the why
- Given the choice cannot be recorded without a why, then "Record the choice" stays disabled until one is written
- Given a decided or final decision, then it shows what was chosen and who decided, in one wording from the server ("Decided by Alice · Dec 9", "Decided by both of us", or "Decider not recorded" for one imported without a decider, with no date beside it); the header names no rule once it is settled; the chooser of a decision both decide sees "Waits on Bob to confirm"
- Given a decided decision, then the other partner can confirm it, and either can reopen it from More, each with a why (component test)

**US-WORK-5** (v1.17.5): As a partner, I want forms to add and change items, so that a change lands on the page, final at once.

- Given a project page, when I add a task or a decision, or change an item's title, status, owner or doer, waits, target, firm due, lead time, or notes, then the change saves at once; a form is a dialog on a laptop and a bottom sheet on a phone (v1.20.4: a field changes in place, and a task or a decision is added by its name in the Add row under the steps, not in a form)
- Given I move a date (a dated field, or a start, finish, booked, or started date with its source), then the form asks why and cannot be saved without one (v1.20.4: the date's own editor asks, and only when it moves or clears a date already set; with no why, nothing is saved)
- Given a change the rules refuse, such as a firm due without who set it, then the form shows the reason in plain words; a loop through blockers names no refs (loop: component test)
- Given an item, when I add or end a blocker or a place, then the project page shows it

**US-WORK-6** (v1.17.5): As a partner, I want to add and change parties and places, so that work names who does it and where.

> **Superseded (v1.20.x)**: replaced by US-HOME-4 and US-HOME-5 (People and firms and Places as tables, with the record in a panel) and US-HOME-8 (editing in place). Original criteria preserved below for history.

- Given `/work/records`, then it lists the parties grouped by kind (people, firms, agencies, groups, agents, other) and the places with what they are part of (v1.20.0: `/work/records` is `/home/records`, People and firms)
- Given about a hundred parties, when I type part of a name, another name, or a trade into "Find a party", then only the parties that match show, still grouped; given none match, then the page says so
- Given I add a place, then it appears in the list, and an item can be put at it
- Given I change a party or a place, then only the fields I changed are saved (component test)

**US-WORK-7** (v1.17.5): As a partner, I want to settle changes held for me and undo agents' changes on my items, so that agents never change what matters without me.

*Superseded in part (v1.19.0): agent writes apply at once and nothing is held, so the settling criteria below are history. The undo criteria stand.*

- (Superseded v1.19.0) Given `/work/review`, then Held for you lists each change an agent asked for, with the record, the change, the agent, its source, the date, and its why (v1.20.0: `/work/review` is `/home/review`)
- (Superseded v1.19.0) Given a held change that was stale when the agent wrote it, then it shows both values: what the agent read and what the field holds now
- (Superseded v1.19.0) Given I apply a held change, then it takes effect and records me as the settler; given I refuse it, then nothing changes
- Given an agent wrote to my items, then Agent changes on your items lists each write once, and the first view counts each once: an item it added reads "Added with" the fields it was made with, and a change lists the fields that write moved; an item it added as Proposed is a proposal, not an agent change: it shows once, under Proposed for you, and no count takes it as an agent change (v1.20.2: a proposal shows on Needs you and in its record, with Yes and No; Agent changes has no Proposed for you; the first view is gone, and Needs you's Agent changes group counts each write once)
- Given an agent run of ten or more writes on my items (one run: one token, no gap over ten minutes; a batch is always one run) (v1.19.2), then my daily notice's New since shows it as one line, by its why when one why covers it ("Sort the tracker into phases · 40 changes by planner"), else "planner made 40 changes", and the count of agent changes on the notice and the first view names it by that line (the newest three runs, the rest counted; v1.20.2: on Needs you, a big run is one row, by that line, that opens its group on Agent changes); a smaller run, and Bob's changes, keep a line per item
- Given an agent change on my items, when I undo it and the agent's values are still there, then the values it replaced come back
- Given an open item an agent added, when I undo it under Agent changes, then it is dropped as a No drops it, with the change recorded
- Given a Proposed item an agent added from one of my captures before v1.19.0, when I (or Bob) answer No under Proposed for you (v1.20.2: on Needs you, or in its record), then it is dropped and the capture goes back to the Inbox in the same write, with both recorded; when I answer Yes, then the capture stays filed
- Given an agent filed one of my captures onto an existing item, when I undo that filing, then the capture goes back to the Inbox
- Given someone changed a field the agent set since (a Yes or No on an item it added among them), then the page shows both values, the agent's and the current one, and no Undo; an undo sent anyway writes nothing
- Given an agent change on an item Bob owns, when I try to undo it, then it is refused: the item's owner undoes it (either of us, when no one owns the item)
- Given an agent's write moved an item I owned, or changed its owner, so that it is now Bob's, then the write is on my review page too, and I can undo it (v1.19.0)
- Given an agent set fields that go together in one write (a wait and the date asked; a firm due and who set it), when I undo it, then all of them come back as one change
- Given a Proposed item for me (one a person proposed, or one an agent made before v1.19.0), then Yes and No show where it does: Needs you, its project page, its decision page, and Proposed for you on `/work/review`; one tap opens it (an unowned project or decision becomes mine) or drops it, and the page offers Undo, which makes it Proposed again (v1.20.0: `/work/review` is `/home/review`) (v1.20.2: Needs you and the item's record, in the panel or on its page; Agent changes shows no proposals)
- (Superseded v1.19.0) Given my agent's change held on an item Bob owns, then that item's page shows it to Bob: what it asks against the value now, what the agent read when that differs, and that it is held for Alice; Alice applies or refuses it there or on `/work/review`, and Bob cannot (v1.20.0: `/work/review` is `/home/review`)
- (Superseded v1.19.0) Given a held change was settled, then the item's history shows it applied or refused, by whom
- Given a change held before v1.19.0, then its history shows it withdrawn and not applied (v1.19.0)
- Given my agent's change applied to an item Bob owns, then it is on Bob's review page, and his one-step undo restores the value it replaced

**US-WORK-8** (v1.17.5): As a partner, I want the Work pages to refresh when anyone changes the tracker, so that we never work from a stale page.

- Given Alice has the Work page open, when Bob changes an item on his own page, then Alice's page shows the change without a reload (v1.20.2: within two seconds, in the row where it is; a row that would now sort elsewhere stays, and "Sort again" shows)
- Given Alice has the Work page open, when an agent changes an item, then Alice's page shows the change, with the agent and its source, without a reload (v1.20.2: the row shows the change; the record's History names the agent and its source)

**US-WORK-9** (v1.17.9): As a partner on a phone, I want the map and the timeline to read at phone width, so that I can see what waits on what and what is coming without a laptop. Checked by `web/e2e/work-visuals.spec.ts`.

> **Superseded (v1.20.0)**: the Map and Timeline pages are gone, with their routes. Original criteria preserved below for history.

- Given I open `/work/map`, then it shows the first project in the first view's order; "Show" picks another project or all open work
- Given a phone, then the map opens in words: each open item of the project with what it is after and what waits on it, each linked, a closed one named with its status and a broken link said in words; given a wider screen, then it opens as the drawing; either can switch with "In words" and "Drawing"
- Given I open `/work/timeline`, then the counts of open work not drawn come first, then dated projects, then the other dated work by date; a bar that runs past an edge of the six weeks ends in a point at that edge

**US-WORK-10** (v1.18.0): As a partner, I want my agent to record the parties and places its sources name, and put work at its places, so that I don't type in a new contractor or where each job happens.

- Given an agent acting for me reads a message that names a new contractor, when it adds the party with the message as its source, then the party is on `/work/records` at once and its change record names the agent, its label, the source, and the why (v1.20.0: `/work/records` is `/home/records`) (v1.20.2: People and firms, `/home/people`)
- Given a party or place exists, when the agent adds another, or renames another, with its name or one of its other names, then it is refused with the existing record's id, and nothing changes
- Given the agent names a party or place by name, then it reaches the one record with that name or other name; given two share it, then it is refused and asked for the id
- Given the agent changes a party's or place's name, other names, kind, or what it is part of, then only those fields change, at once; a place or group inside itself is refused
- Given the agent puts an item at a place, or ends it there, then the item's places show it at once and its history records the change
- Given an `agent-read` token, then each of these is refused and nothing changes (v1.19.1: the tracker is always open)
- Given a source states a party's trade, license, who to reach it through, who referred it, or that it is one of us, or a place's plan area, when the agent sets it, then it applies at once and its change record names the agent, the source, and the why (v1.19.0)
- Given two entries of one person or firm, when the agent merges the duplicate into the one to keep, then everything that named the duplicate names the kept one, which takes the duplicate's names as other names and its value for each blank field; where both have a value the kept one's stays, and the reply lists the other (v1.20.2.2)
- Given a dry run of a merge, then it lists what would move and what would not carry over, and nothing changes (v1.20.2.2)
- Given a merged duplicate, then it is in no list or picker, its page keeps its history and says what it was merged into, and no write can name it (v1.20.2.2)
- Given a merge, when either of us taps Undo on any line that offers it, then the whole merge is taken back; given something it moved has changed since, then nothing is (v1.20.2.2)

**US-WORK-11** (v1.19.0): As a partner, I want my agent to put our projects in phases with a priority and the steps under each in order, so that each project's list reads in the order we will do it.

- Given an agent acting for me, when it adds a phase with a name and a place in the order, then the phases read back in that order, each with its start and end dates when it has them; an end before the start is refused
- Given a project, when the agent puts it in a phase with a priority (must, should, could, or won't), then the project's phase and priority show on its record at once; given a step, then a phase or priority on it is refused
- Given the steps under a project, when the agent gives each a position, then each keeps it (v1.20.3: a position is an insert, and the rest move down one); given a project, then its position is its place within its phase and priority (before v1.20.3, a position on it was refused)
- Given an item, when the agent moves it under another project or changes its type, then it keeps its ref, and what no longer fits (a phase and priority, an owner, or a decision's pick) is cleared and recorded; it goes last in its new group (before v1.20.3, its position was cleared)
- Given a batch of phases, moves, and order fields, when one change is refused, then none is kept and the agent is told which; given a dry run, then each change's result is reported and nothing is kept
- Given an agent's move or order change on my item, when I undo it on the review page, then the item goes back where it was, with what the move cleared
- Given an agent's batch, when I ask the agent to take it back, then every change of it is undone at once, each item back in its place with its owner, pick, phase, and priority, each merge reversed, and a phase it added kept; given something it set changed since, then nothing is undone and the agent tells me what changed (v1.20.5)
- (Superseded: rewritten below before release) Given an agent acting for me moves or merges an item Bob owns, then it is held for Bob, who applies or refuses it; given it moves my own item under Bob's project, then it applies at once and Bob is asked nothing
- Given an agent acting for me moves or merges any item, mine or Bob's, then it applies at once, and the item's owner before the move can undo it on the review page
- Given an agent's merge of my item, when I undo it on the review page, then the item is back as it was, with its former IDs, unless the item it merged into has merged on since
- (Superseded: rewritten below before release) Given an agent rewrites an item's notes, then the rewrite waits for my yes
- Given an agent rewrites an item's notes, then the rewrite applies at once, and the item's owner can undo it
- Given an `agent-read` token, then each of these writes is refused and nothing changes (v1.19.1: the tracker is always open)

**US-WORK-12** (v1.19.0): As a partner, I want to say yes to everything one agent has waiting for me in one step, so that I approve a large rework after one review instead of one tap per change.

*Superseded before release (v1.19.0): agent writes apply at once and nothing waits for a yes, so there is nothing to say yes to. Yes to all was removed with the held changes; US-WORK-13 states what replaces it.*

- Given an agent has Proposed items and held changes waiting for me, then the review page shows, for that agent, how many of each, and "Yes to all" with the total
- Given I choose "Yes to all", then a confirm gives the count before anything happens; when I confirm, every one of them takes effect together
- Given one of them changed since the agent asked, or a rule now refuses it, then none takes effect and the page names the one that failed
- Given a change held for Bob, then it is not in my "Yes to all"
- Given I said yes to all, then each change is recorded as mine, with the agent's why and source

**US-WORK-13** (v1.19.0): As a partner, I want what I ask my agent to change to be changed at once, on any item either of us owns, so that neither of us spends time approving it a second time.

- Given an agent acting for me sets a field, a date, a status, an owner, notes, a move, or a merge, on my item or Bob's, then it applies at once, and the reply says it applied
- Given the change breaks a rule (a decision marked done, an owner on a task, a loop, a merged item changed back), then it is refused with its reason, and nothing changes
- Given the agent read an older value than the one stored, then the change still applies, and its record keeps the value the agent read beside the value it replaced
- Given an agent adds a project or decision and names no owner, then it lands open and is mine
- Given an agent change applied, then it is on the review page of the item's owner (and of its owner before, when the change moved it or changed its owner), with an Undo
- Given a Proposed item left from before, then the agent may open it or drop it at once
- Given I tell the agent in my own words to delete an item that never should have been there, then it shows me what would go, and on my word the item, everything under it, and their history are gone for good, with no Undo; a change of mind is a drop instead (v1.20.6)
- Given I ask the agent to record a decision's choice, then the chosen options are decided and the rest dropped at once, and the decision lands Final, even one we both decide, so Bob is asked nothing; the decision's owner can undo it, which reopens the decision
- Given I ask the agent in my own words to reopen a decided or final decision, then it shows me the options and work that would open again, and on my word they do, with my words in the history; one Undo on the review page takes the whole reopening back; given no owner's words, the agent's call is refused (v1.21.1)

**US-WORK-14** (v1.19.1): As a partner, I want links to the pages of what my agent names or changes, and an Undo for every change it makes, so that I can see and take back anything at once.

- Given I ask my agent for an item or where to see it, then it gives the item's full link in couplefins: a project or decision opens its page, an option its decision's, a task its row on its project's page (v1.20.2: a task opens its own page, `/home/tasks/<id>`)
- Given my agent changes something, then its reply links the page of what changed and the review page where I can undo it
- Given my agent set or moved a date, added a blocker, or put an item at a place, on an item I review, when I tap Undo on the review page, then the date comes back with its source, the blocker or the place ends, in one step
- Given my agent ended a blocker on an item I review, when I tap Undo on the review page, then the item waits on it again (v1.20.10)
- Given my agent changed a party's, place's, or phase's fields, when either of us taps Undo, then they get back the values the change replaced; given the agent added one, then it shows with no Undo, since nothing is deleted
- Given something the agent set changed since, then the review page shows both values and no Undo

### Home (v1.20.x)

Home is the second tier of the app: the household's projects, tasks, decisions, people and firms, and places, in a full-width table tool with a panel beside the list. It replaces the Work pages (US-WORK-1, 3 and 6). Each criterion is checked by a Playwright spec at phone (390x844), laptop (1440x900) and wide (1920x1080) width, or by a component test where marked (v1.20.2: a desktop criterion at laptop and wide width, US-HOME-9 at phone width). Spec: `docs/backlog/v1.20.x.md`.

**US-HOME-1** (v1.20.0): As a partner, I want Money and Home as two tiers with a menu each, so that I see only the pages of the job I am doing.

- Given any page, then a Money | Home switch heads the sidebar, and on a phone the top bar (v1.20.2: a sidebar folded to icons beside a panel keeps the switch as two icons)
- Given I choose Home, then the menu lists Home's pages: the first view, Agent changes, People and firms, and Places (v1.20.2: Projects, Needs you, Tasks, Decisions, People and firms, Places, Captures (now Inbox), and Agent changes; Needs you alone shows a count); given I choose Money, then it lists Dashboard, Transactions, Settle Up, Budget, Insights, Ownership, and Upload
- Given Ownership, then it holds the old House page, Plan by area, and House setup
- Given Settings, then it holds Account and Tokens, and `/account` folds into it
- Given the app, then no link, menu entry, or button leads to `/work`
- Given an old `/work` or `/house` link, then it lands where any unknown path does

**US-HOME-2** (v1.20.0): As a partner, I want one name for each thing in every layer, so that what an agent says, what the pages say, and what the export says are the same.

- Given the agent tools, the ext routes, the scopes, and the export, then each uses the nouns in the Home vocabulary (`docs/domain.md`) and the names in the spec's v1.20.0 item: routes under `/home`, `/notices`, and `/money`; scopes `home:read`, `home:write`, `home:export`, `notices:read`, `notices:reply`, `money:read`, and `money:write`; tools such as `search_items`, `get_item`, and `update_item`; and `record_kind` in place of `record_table` in the export's changes
- Given the export, then it has no `priority_lists`
- Given every agent read tool, then it is marked read-only; given every write tool, then it is not (test over the tool list)
- Given a token of each role, when it calls a path in its scopes, then it works; when it calls a path outside them, then it gets 403

**US-HOME-3** (v1.20.1): As a partner, I want every Home page to open fast, so that the tool keeps up with me.

- Given the seeded benchmark of 600 items and 20,000 changes, then each Home read takes under 150 ms
- Given any Home page, then it makes one read for what it shows (v1.20.2: no page reads the whole tracker, and no read waits for another to start; a record's page reads the record and its work side by side, and the menu's count is a read of its own)
- Given I change a task, or the other partner or an agent changes one, then the page stays where I am: no reload, no jump to the top, the row I was looking at stays in place, and Undo shows at the bottom (v1.20.1)
- Given a live change from another tab, the other partner, or an agent, then each open page updates in place within about a second, with no reload, and every figure on it is current: it rereads what it shows, since each read is fast (v1.20.1; the maintainer chose every number right over the least data)
- Given a burst of changes, such as an agent run of forty writes, then an open page refreshes once or twice, not once per change

**US-HOME-4** (v1.20.2): As a partner, I want a task to look like a task, so that I see what needs doing without opening it.

- Given Tasks, then every row shows, in the same column on every row: the circle to mark it done, the title, status, who, due, waits on, place, and project (v1.20.2: the project is the group's header while Tasks groups by project, its default; where the pane is narrow, as at 1440 px with the panel open, place and waits on leave the table and the Columns menu marks them "No room")
- Given a decision, then it is visibly not a task
- Given a table, then its groups fold, each with a count, and its fixed views show as tabs, each with a count
- Given a table, then it has search, filter, group by, hidden columns, resized columns, compact or comfortable rows, a sticky header, and an Add row at the foot of each group (v1.20.2: of each group a new row can join) (v1.20.4: the Add row is a field: I type the name and press Enter, and the new row is last in that group)
- Given a table cell, when I click it, then its row opens in the panel; a related record (the project, the firm, the place, what it waits on) opens from the panel's fields, never from a cell (v1.20.2) (v1.20.4: a click on a cell that can be edited opens its editor; the title and every other cell open the row)
- Given Home at 1440x900 or 1920x1080, then the page has no centered max width: wider screens show more columns, not wider margins
- Given Tasks, then it has a By date view

**US-HOME-5** (v1.20.2): As a partner, I want a record to open beside the list, so that I keep my place.

- Given I click a row, then its record opens in a right panel with its own URL, and the list stays usable
- Given a related record in the panel, when I click it, then it opens in the panel; when I choose Back, then the panel walks back one record
- Given a panel, when I choose "Open page", then the full page of the record opens
- Given a 1440 px wide screen and an open panel, then the sidebar folds to icons

**US-HOME-6** (v1.20.3): As a partner, I want Home to open on the phases, so that I see the work in the order we will do it.

- Given I open Home, then it opens on Projects, which lists phase, then priority (Must, Should, Could, Won't, none), then position (v1.20.2: by phase alone)
- Given a phase whose projects are all done or dropped, then a list grouped by phase (Projects, or Tasks and Decisions grouped by phase) leaves it out unless a row of the view is in it, so Done still lists it with its projects; a phase with no project yet still shows, to add one to
- Given a project with open steps on Projects, when I expand it, then they show under it in order, and it stays expanded in this browser; Group shows or hides every project's steps (on a phone a project does not expand: its record lists its steps)
- Given Board, then it shows the same order, with phases as columns (deferred: the Board is not built until the maintainer asks for it)

**US-HOME-7** (v1.20.3): As a partner, I want to drag to prioritize, so that I set what comes first with my hand.

- Given Order, when I drag a row within its group, then it takes that position
- Given Order, when I drag a project into another priority or phase, or onto its header, then it takes both; during the drag, the priorities of its own phase that have no project show their headers, and "Move to…" reaches an empty one in any other phase; when I drag a step among another project's steps, onto its header on Tasks or Decisions, or onto its row on Projects, then it moves to that project
- Given a table sorted another way, then dragging is off and the table says "Sorted by … · Back to order" (v1.20.4: "Not grouped · Back to order" for a list with no groups); when I choose Back to order, then dragging works again
- Given a row, when I press Alt+Up or Alt+Down, or choose Move up, Move down, or "Move to…" from its grip, then it moves as a drag would; at its group's edge the keys go on into the next group, but not into a folded one, nor out of a project whose steps show on Projects
- Given any move, then the page offers Undo, and Undo puts the row back
- Given a move, when I reload, then the order is the same
- Given an agent reads the items, then it reads the same order

**US-HOME-8** (v1.20.4): As a partner, I want to edit where I read, so that an everyday change takes a moment and not a dialog.

- Given a field in a cell, the panel, or a record page, when I change it, then it saves there (a pick saves at once; a text saves with Enter, Tab, or leaving it, the browser's Back included; Escape cancels)
- Given I typed or picked something and leave before it can be saved, then a message says what is missing and that it was not saved; after Escape, or with nothing typed or picked, no message shows
- Given a text field with nothing typed since its last save, when I press Cmd+Z or Ctrl+Z, then the last change is undone; once I type, the key takes back my typing
- Given an editor opens, is used, or closes, then nothing else on the page moves, and a save moves no neighbour
- Given a record, then its empty fields that few use wait behind "Show details", on every width; its notes, and what an open task or decision waits on, always show
- Given a record open in the panel, on its page, or on the phone, when I click its title and change it, then it saves there, with Undo; in the table, a click on a title opens the record
- Given any field Home shows, when I look for how to change it, then there is one editor, in place, and no dialog also edits it
- Given I move or clear a date, then the picker asks why, and nothing is saved until there is a why; there is no Save button: a day, Enter, or leaving the picker saves once every part is there. A first date asks no why. "Dec 22", "12/22", and YYYY-MM-DD are taken; with no year, it is the next such day, or the last one for Asked and Started; the message names the year when it is not this one
- Given an Add row, when I type a name and press Enter, then the record is added with its group's values, the field clears at once and keeps focus for the next name, the new row and the field stay in view unless I have scrolled away, and a message says so, with Undo (a new person, firm, or place has none, since nothing is deleted); leaving the row adds nothing and keeps the text, Escape clears it, and the message names a refused name, which comes back as soon as the field has no other
- Given a project's steps (its page, its rows on Projects, or its record), an open decision's options, or the places inside a place, then each ends in its own Add row; a project's adds a task or a decision, while it is open
- Given a view a new record would not be in, such as Done or With work, or a search or a filter, then the list has no Add row
- Given an Add that one row cannot make whole, then a small dialog asks for the name and the one thing missing: a task's or a decision's project, or whether it is a person, a firm, or another kind; its title says for whom a task is, Enter goes to the first empty part, and a refusal shows in it
- Given I select rows, then a bulk bar offers status, who, due, move to project, and "Merge into…"; given I use it, then every selected row changes in one write, and one Undo puts them all back (deferred: no row selection, bulk bar, or merge until the maintainer asks for them)
- Given the grid, then the keyboard moves through its cells (deferred: Tab and Enter reach every control; arrow keys through the cells wait until the maintainer asks for them)

**US-HOME-9** (each sub-release): As a partner on a phone, I want a layout made for the phone, so that I use Home with one hand and desktop loses nothing for it.

- Given a phone (390x844), then Money | Home is at the top and Home's tabs are Phases, Needs you, Projects, Tasks, and More (v1.20.2: Projects, Needs you, Tasks, Decisions, and More)
- Given a list, then it is rows, not cards
- Given an open task, when I tap its circle once, then it is done
- Given a row, when I tap it, then its record opens full screen
- Given a list in Order, then each row that can move has a Move button, whose sheet has Move up and Move down, each with where it lands (v1.20.3, with drag; a phone has no drag)
- Given a field on a phone, when I tap anywhere in its row, then it is edited: a text in place, and a menu, a list, or a date in a sheet (v1.20.4)
- Given a group on a phone, then its Add row is a field as on a desktop, and a project's steps have one row for a task and one for a decision (v1.20.4)
- Given any sub-release, then the phone layout ships with the desktop feature it covers, and no desktop feature is cut or limited to suit the phone (the maintainer's ruling of 2026-12-18)

### Asking Questions (v1.5.x)

A natural language assistant for quick answers without page-hopping. Optional — the app works identically without it.

**Goal**: Get instant answers to spending, budget, and settlement questions during solo prep or the together session.

**US-CHAT-1** (v1.5.x): As a partner, I want to ask spending questions in plain language and get answers from our data.

- Given the chat panel is open, when I type "How much did we spend on dining in March?", then the assistant queries our transaction data and responds with the total, broken down by category if relevant
- Given I ask "Who owes whom for March?", then the assistant returns the settlement balance for that month
- Given I ask a question about a month with no data, then the assistant tells me no transactions exist for that period
- Given I ask an ambiguous question ("How's the budget?"), then the assistant asks a clarifying follow-up or assumes the current month and states its assumption

**US-CHAT-2** (v1.5.x): As a partner, I want the chat panel accessible from any page without losing my place.

- Given any page in the app on desktop, then I see a small icon tab on the right edge of the viewport
- Given I click the icon tab (or press ⌘K), then a chat panel expands from the right and the page content compresses to make room
- Given the panel is open, then I can still interact with the page content (scrolling, clicking links) — the content is narrower but fully functional
- Given I close the panel (click close button, press Escape, or press ⌘K again), then the content expands back and my conversation is preserved until I navigate away or refresh
- Given the API key is not configured, then the icon tab does not render

**US-CHAT-3** (v1.5.x): As a partner, I want the assistant to know who I am and what month it is without me having to say so.

- Given I'm logged in as Alice and ask "What do I owe?", then the assistant checks settlement for the current active month from Alice's perspective
- Given I ask "Are we over budget?", then the assistant checks household budgets for the current month
- Given I ask about "last month", then the assistant resolves it relative to the current date

**US-CHAT-4** (v1.5.x): As a partner, I want to see the assistant's progress when it's looking things up.

- Given the assistant needs to query data, then I see a brief indicator ("Looking up March spending...")
- Given the response is streaming, then I see text appear progressively (not all at once after a delay)
- Given a tool call fails, then I see a clear error message and can retry my question

**US-CHAT-5** (v1.5.x): As a partner, I want the assistant's responses to be well-formatted — not a wall of text.

- Given the assistant returns a spending breakdown, then I see it as a compact table or list (not a paragraph of numbers)
- Given the assistant references a specific transaction, then I see merchant, amount, date, and category inline
- Given the assistant returns a budget summary, then I see group names with spent/budget amounts and health indicators matching the Budget page's visual language

**US-CHAT-6** (v1.5.x): As a partner on mobile, I want to ask questions without the chat blocking the whole app.

- Given I'm on a mobile viewport, then the "More" menu includes an "Ask" item (alongside Upload and Settings)
- Given I tap "Ask", then I navigate to a full-screen chat page with a back button
- Given I'm in the chat page, then the experience is identical to the desktop panel — same messages, same streaming, same tool indicators
- Given I press back, then I return to the page I was on (conversation is lost on navigation, same as desktop)

**US-CHAT-7** (v1.5.x): As a partner, I want to see example questions so I know what to ask.

- Given I open the chat panel (or page) with no prior messages, then I see 3-4 suggested questions as tappable chips
- Given the suggestions are context-aware: if there's an outstanding balance, one chip is "Who owes whom?"; if budgets are set, one is "Are we on budget?"
- Given I tap a suggestion, then it populates the input and sends immediately

**US-CHAT-8** (v1.5.x): As a partner, I want to update budgets through the chat with a confirmation step.

- Given I say "Set the Food & Dining budget to $700 for April", then the assistant shows a confirmation card: "Set Food & Dining to $700.00 for April 2026? [Confirm] [Cancel]"
- Given I click Confirm, then the budget is updated and the assistant confirms the change
- Given I click Cancel, then nothing changes and the assistant acknowledges the cancellation
- Given the month is finalized, then the assistant tells me the month is locked and I need to unfinalize first

**US-CHAT-9** (v1.5.x): As a partner, I want to edit transaction splits through the chat with a confirmation step.

- Given I say "Change the Whole Foods transaction from March 15 to 70/30", then the assistant finds the matching transaction and shows a confirmation card with transaction details and the proposed split change
- Given multiple transactions match, then the assistant lists them and asks me to clarify which one
- Given I confirm, then the split is updated and the audit trail records the change

**US-CHAT-10** (v1.5.x): As a partner, I want to tag transactions through the chat.

- Given I say "Tag all the Uber Eats transactions from March as household", then the assistant shows a confirmation card listing the affected transactions and the proposed change
- Given I confirm, then the transactions are updated (household flag set, audit trail recorded)
- Given the count is large (>10), then the assistant confirms the count before showing the full confirmation

**US-CHAT-11** (v1.5.x): As a partner, I want the chat assistant to have personality so it feels like talking to a person, not a robot.

- Given I open the chat panel, when the assistant responds, then the tone matches the configured voice — not a generic AI assistant
- Given I ask about spending, then the assistant frames numbers conversationally using the voice's vocabulary and style
- Given I ask about budgets, then the assistant uses plain language and gives actionable reads, not dry summaries

**US-CHAT-12** (v1.5.x): As a partner, I want to choose between chat personalities so I can pick the tone I prefer.

- Given the Account page, then I see a "Chat personality" selector alongside the theme toggle (v1.20.0: on the Settings page)
- Given I select "Fiona" (default), then chat responses use Fiona's warm Southern CPA voice
- Given I select "Standard", then chat responses use a neutral, minimal-personality tone
- Given I change my voice, then my next chat message uses the new voice (no page refresh needed — the system prompt rebuilds per request)

**US-CHAT-13** (v1.5.x): As a partner, I want to start a new conversation so I can ask an unrelated question without earlier context biasing the assistant.

- Given the chat panel has messages, then I see a "New conversation" control in the controls row above the input
- Given I click "New conversation", then the message list clears immediately and the suggested questions reappear
- Given no messages exist, then the control is hidden (nothing to clear)

**US-CHAT-14** (v1.5.x): As a partner, I want to copy the assistant's reply so I can paste a figure into Monarch or a message.

- Given a completed assistant reply, when I hover the bubble (desktop) or view it on mobile, then I see a Copy icon
- Given I click Copy, then the reply's markdown is on my clipboard and the icon briefly changes to a check with "Copied" tooltip
- Given a reply is still streaming, then Copy is disabled on that bubble until completion

**US-CHAT-15** (v1.5.x): As a partner, I want to regenerate the assistant's last reply so I can try again when it missed the question or a tool failed.

- Given the last message is a completed assistant reply, then I see a Regenerate control in the controls row above the input
- Given I click Regenerate, then the last reply is removed and a new reply streams in its place (replace-in-place — no version toggle)
- Given streaming is in progress, then Regenerate is disabled
- Given the last reply errored, then Regenerate is still available

**US-CHAT-16** (v1.5.x): As a partner hitting the conversation length limit, I want a clear message telling me what to do next.

- Given I send a message and the conversation exceeds the backend cap (50 messages), then I see an inline error: "This conversation is full. Start a new one to continue."
- Given the error, then the New Conversation control is visibly emphasized so recovery is a single click

**US-CHAT-17** (v1.8.x): As a partner, I want to ask the assistant about anything I can see in the app, so I never have to leave the conversation to look something up.

- Given a month with uploads, when I ask "what did our March reconciliation look like?", then the assistant calls get_reconciliation_report and answers with totals, per-person paid vs. fair share, and the gross settlement matching the Transactions page
- Given uploads exist, when I ask "when did Bob last upload?", then the assistant answers from get_upload_history with the date, filename, and transaction count shown on the Upload page
- Given tagged transactions, when I ask "what tags do we use?", then the assistant lists the distinct tags from get_tags
- Given an edited transaction found via search, when I ask "who changed it?", then the assistant reports the edit timeline and import provenance from get_transaction_history
- Given configured budgets, when I ask "which budgets are set for April?", then the assistant lists the configured amounts (not spending) from get_budgets
- Given category mappings, when I ask "how are our categories organized?" or "anything unmapped?", then the assistant answers from get_category_setup
- Given recorded settlements, when I ask "what payments have we recorded?", then the assistant answers from get_settlement_activity including what each payment covered
- Given a year of data, when I ask "how's the year going?", then the assistant answers from get_dashboard_summary with YTD totals and per-month settlement status matching the Dashboard
- Given my adjustment account is configured, when I ask "what adjustments would March produce?", then the assistant previews my adjustment rows from get_adjustments_preview

**US-CHAT-18** (v1.8.x): As a partner, I want to manage budgets and categories through the chat, so routine setup doesn't require leaving the conversation.

- Given a configured budget, when I ask "delete the Food & Dining budget for March", then the assistant proposes the deletion with a confirmation card showing the current amount being deleted, and nothing changes until I confirm
- Given budgets in June, when I say "use the same budgets for July", then the assistant proposes copying them, the card states how many will be copied and how many are skipped (existing budgets are never overwritten), and confirming creates them
- Given a category group, when I ask to create, rename, or delete a group, then the assistant proposes it; a delete proposal states where the group's categories go (another group or unmapped) and that its budgets are deleted
- Given unmapped categories, when I ask "map Pets to Lifestyle", then the assistant proposes the mapping; an unknown group name is rejected with the list of valid groups
- Given a category, when I ask "count personal Groceries spending toward the budget", then the assistant proposes toggling include_personal, showing the current and new value
- Given I ask the assistant to change my password, theme, or chat voice, then it declines and points me to the app — those remain human-only

**US-CHAT-19** (v1.8.x): As a partner, I want to settle up and close months through the chat with explicit confirmation, so money-touching actions are never applied on my behalf silently.

- Given an open month, when I ask to finalize it, then the assistant proposes the lock with the same advisory warnings the app shows (missing uploads, outstanding balance, unmapped categories), and only confirming locks the month
- Given a finalized month, when I ask to unlock it, then the assistant proposes the unlock and confirming reopens the month
- Given I tell the assistant "I paid Bob back $500 via Venmo", then it proposes recording the settlement (amount, direction, method), and confirming records it identically to the Settle Up page — a settlement recorded without explicit coverage covers its settled-at month (v1.11.0)
- Given an outstanding balance, when I say "let's call it even", then the assistant proposes waiving the total outstanding balance with its amount and direction on the card
- Given a recorded settlement from get_settlement_activity, when I ask to delete it or to link/unlink its bank transaction, then the assistant proposes the change with the concrete transaction and settlement details, and confirming applies it with the same month-lock guards as the app
- Given a settlement proposal I don't confirm, then nothing is recorded and the ledger is unchanged

**US-CHAT-20** (v1.8.x): As a partner, I want the assistant to compute complex analyses with code, so projections and multi-step math are exact instead of estimated.

- Given months of data, when I ask "project our year-end Food & Dining total", then the assistant runs code in the sandbox that calls the read tools programmatically, aggregates there, and answers with the computed figures — raw transaction lists never flood the conversation
- Given a running computation, then the chat shows a code card with the command and, when finished, collapsible stdout/stderr with the exit status
- Given the sandbox calls a read tool, then the call still renders as a "Looking up…" indicator; write tools are never callable from code
- Given code execution is disabled by config (CHAT__ENABLE_CODE_EXECUTION=false), then the assistant answers with direct tool calls only

**US-CHAT-21** (v1.8.x): As a partner, I want to hand open-ended investigations to a research subagent, so a deep dive doesn't derail my conversation.

- Given a broad request like "find anomalies this year" or "audit our splits for mistakes", then the assistant calls delegate_analysis once, progress shows as a single "Looking up deep analysis…" indicator, and the reply cites concrete figures and transaction IDs from the subagent's summary
- Given the subagent hits its turn limit mid-investigation, then the assistant still receives its partial findings (prefixed as truncated) rather than an error
- Given the subagent runs, then it uses read tools only — it can never propose or apply mutations, run code, or delegate further

**US-CHAT-22** (v1.8.x): As a partner, I want to choose how hard the assistant thinks per question, so quick lookups stay fast and audits get depth.

- Given the chat panel, then an Effort control (Quick / Standard / Thorough) sits by the input, my choice persists across sessions on this device, and each request is sent with the matching effort level
- Given Quick, then simple questions answer with minimal latency; given Thorough, then multi-step analyses get the deepest reasoning

---

## User Journeys

### Journey 1: First-Time Setup

| Step | Screen | Action | Result |
|---|---|---|---|
| 1 | Welcome | Open app for the first time | Welcome screen with a name and a password for each person |
| 2 | Welcome | Enter "Alice" and "Bob" with their passwords, click Get Started | Both persons created, each with a password |
| 3 | Login | Pick "Alice", enter her password | Signed in; the session lasts 7 days |
| 4 | Account | Optional: Security → Link Apple ID | Alice can sign in with Apple from then on |

### Journey 2: Solo Prep (Monthly Upload + Review)

| Step | Screen | Action | Result |
|---|---|---|---|
| 1 | Dashboard | Open app days before together session | See upload status — Alice hasn't uploaded for March yet |
| 2 | Upload | Navigate to Upload, select March CSV | Preview shows 47 transactions, 23 shared |
| 3 | Upload | Click Confirm Import | Transactions saved, success summary |
| 4 | Transactions | Navigate to Transactions for March | See shared transactions; notice "Uber Eats" is miscategorized |
| 5 | Transactions | Select 3 Uber Eats transactions, bulk-edit category to "Food Delivery" | All three updated, audit trail recorded |
| 6 | Dashboard | Return to Dashboard | Upload status shows Alice uploaded; Bob hasn't yet |

### Journey 3: Together Session (Settle + Budget + Finalize)

| Step | Screen | Action | Result |
|---|---|---|---|
| 1 | Dashboard | Both open app together in April | Settlement card: "Alice owes Bob $347.50 · covers Feb–Mar", both uploaded |
| 2 | Dashboard | Click "Settle Up →" | Navigate to Settle Up page |
| 3 | Settle Up | See hero for the selected year: "Alice owes Bob $347.50" with charged/paid totals | Month rows: February unsettled, March showing its residual after the rent transfer's portion landed on the 1st |
| 4 | Settle Up | Select the matching Venmo catch-up transfer, mark it as a settlement covering February + March | One portion per covered month settles each month's net — year balance $0.00, both months show as settled |
| 5 | Budget | Navigate to Budget for March, toggle to YTD | Food & Dining at 92% (amber), Travel at 40% (teal) |
| 6 | Budget | Discuss — agree to eat out less next month | — |
| 7 | Budget | See "Set up April budgets?" prompt, click it | Month picker advances to April |
| 8 | Budget | See "Copy budgets from March" card, click it | April budgets created instantly |
| 9 | Budget | Tap Food & Dining, edit amount from $800 to $700 | Budget updated for April only |
| 10 | Settle Up | Expand March's row, click Lock Month; repeat for February | Both months finalized, lock indicators appear |
| 11 | Dashboard | Return to Dashboard | February + March locked; April budgets ready |

### Journey 4: Budget Review

| Step | Screen | Action | Result |
|---|---|---|---|
| 1 | Budget | Navigate to Budget for current month | If budgets set: groups with progress bars. If empty: copy card or add-first-budget |
| 2 | Budget | (If empty) Click "Copy budgets from [month]" | Budgets appear instantly, summary stats populate |
| 3 | Budget | Scan urgency-sorted groups | Over-budget groups at top (coral), near-limit (amber), on-track (teal) |
| 4 | Budget | Toggle to YTD | Cumulative spending with gap indicators per group |
| 5 | Budget | Expand "Food & Dining" | Per-category breakdown with include_personal toggles |

### Journey 5: Settings & Configuration

| Step | Screen | Action | Result |
|---|---|---|---|
| 1 | Settings | Navigate to Settings | Sections: Appearance, Security, People, Tokens (v1.20.0: Category Groups are on Budget) |
| 2 | Settings | Toggle theme to Dark | App switches immediately |
| 3 | Budget | See "Unmapped: Coffee Shops & Treats" under Category Groups | New category from recent upload |
| 4 | Budget | Assign to "Food & Dining" group | Mapping saved |
| 5 | Settings | Set adjustment account: "Shared Adjustments" | Enables export on Transactions page |

### Journey 6: First-Time Budget Setup

| Step | Screen | Action | Result |
|---|---|---|---|
| 1 | Budget | Navigate to Budget for first month with data | "Add your first budget" empty state — no previous month to copy from |
| 2 | Budget | See unbudgeted spending below empty state | Groups with actual spending and average hints as context |
| 3 | Budget | Click "Add budget", select "Food & Dining" | Amount input with hint: "Avg: $750/mo" |
| 4 | Budget | Enter $800, save | Food & Dining appears with progress bar |
| 5 | Budget | Add budgets for remaining groups | ~5 minutes, guided by average spending hints |
