# Domain Knowledge

## Monarch Money

[Monarch Money](https://www.monarchmoney.com) is a personal finance app. Each person in the couple has their own Monarch account. They categorize transactions using a shared category structure.

### CSV Export Format

Monarch exports transactions via Settings > Data > Download Transactions. The CSV has these columns:

| Column | Description |
|---|---|
| Date | Transaction date |
| Merchant | Merchant name |
| Category | User-assigned category |
| Account | Bank/credit card account name |
| Original Statement | Raw statement description from the bank |
| Notes | User-added notes |
| Amount | Negative = expense, positive = income/refund |
| Tags | Comma-separated tags |

### Tag Conventions

The couple uses Monarch tags to classify transactions:

- **`shared`** or **`split`** tag (case-insensitive): marks a transaction as a household expense and defaults to a 50/50 split
- **`joint`** tag (case-insensitive): marks a purchase one person paid from a personal account that the joint account should pay for. It wins over every other split tag (see "Advances and repayments")
- **`household`** tag (case-insensitive): marks a transaction as a household expense without implying a split — for expenses relevant to the couple's shared life but paid individually (e.g., concert tickets bought separately for an event you attend together)
- **`sXX`** tag (e.g., `s70`): sets the payer's share to XX%. Authoritative — overrides any default from other tags. If multiple `sXX` tags are present, the highest value wins (payer takes the most share)
- **Person name** tag (e.g., `bob`): marks a transaction as spotted — the payer fronted the money but the other person owes 100%. A spotted expense is the *beneficiary's* personal spending, so `household` stays false. Detected by matching tags against known person names (case-insensitive). Reserved tags (`shared`, `split`, `household`, `settlement`, `joint`) are never treated as person names.
- **`settlement`** tag (case-insensitive): marks a transaction as a settlement payment (e.g., Venmo transfer to your partner). Sets `is_settlement=true`, which excludes the transaction from both spending totals and budget calculations. You can also link settlement transactions from the Settle Up page instead of tagging in Monarch.
- **Namespaced labels** (v1.15.3): a tag of the form `<namespace>:<value>` (regex `[a-z][a-z0-9-]*:[a-z0-9][a-z0-9 ._-]*`, e.g. `line:mortgage`, `pot:bills`, `source:gift`, `line:home loan`) is a label for consumers. The namespace holds lowercase letters, digits, and `-`; the value starts with a letter or digit and may hold letters, digits, spaces, `.`, `_`, and `-` (tags are stored lowercased). A label is never a split, reserved, or person-name tag, so `line:mortgage` beside `s50` leaves the split at 50. An import never removes a label, whether it came from Monarch or the app: a re-import whose source lacks a stored label keeps it. To remove or rename a label, edit the row's tags in the app's tag editor. `GET /reconciliation` and the chat `search_transactions` tool take `tag_prefix` (a namespace such as `line:`) to return only rows carrying a tag in that namespace, and so does the Read API's `GET /api/ext/v1/money/transactions` (v1.17.6; the path since v1.20.0). `share:<kind>` is live (v1.15.4; see "Co-owned home"); `loan:<slug>` is live (v1.15.5; see "Loans").
- Tags are dynamic — any integer 0-100 is valid for `sXX` (e.g., `s0`, `s30`, `s100`)

**Input vs. internal representation**: Tags are the *input mechanism*. Internally, each transaction stores three fields: `payer_person_id` (who paid), `payer_percentage` (their share, 0-100, always set), and `household` (budget-relevant to the couple, bool).

| Tags | `household` | `payer_percentage` | Type |
|---|---|---|---|
| (none) | false | 100 | Personal |
| `shared` or `split` | true | 50 (default) | Shared |
| `shared, sXX` | true | XX | Shared (custom split) |
| `shared, s100` | true | 100 | Household (no settlement) |
| `household` | true | 100 (no split implied) | Household (no settlement) |
| `household, sXX` | true | XX | Household + split |
| `sXX` alone | false | XX | Personal split |
| person-name (e.g., `bob`) | false | 0 | Spotted |
| `joint`, with any other tag but `settlement` | true | 100 | Advance (the joint account owes the payer) |
| person-name + `sXX` | false | XX | Personal split (sXX overrides spotted) |
| `settlement` | false | 100 | Settlement payment |

The `settlement` tag also sets `is_settlement=true`, which excludes the transaction from both reconciliation math and budget totals.

The couple can set splits either way: tag transactions in Monarch before exporting, or edit split percentages and household flags directly in the app after uploading. Both workflows produce the same internal representation.

### Reconciliation Math

For each transaction where `payer_percentage < 100`:
- `payer_share = |amount| × (payer_percentage / 100)`
- `other_share = |amount| × ((100 - payer_percentage) / 100)`

Sum across all settlement-relevant transactions for a period (a single month or an arbitrary date range) → net result: "Person A owes Person B $X"

That per-period sum is a month's **gross position**. Actual settlement runs on **explicit coverage** (v1.11.0): every settlement records the exact months it covers as a list of **(year, month, amount) portions** summing to the settlement amount. Coverage is never inferred, and portions are the only mechanism:

- **Monthly rent transfer** — one portion: $1,500 covering its rent month. (In real life this is three transactions — the rent Check of −$3,000 split 50/50 plus both Venmo transfer legs of $1,500 — the legs are linked to the settlement and excluded from reconciliation; the portion records which month the payment covers.)
- **Catch-up lump** — one portion per covered month, allocated at record time in Python and stored. Each covered month is brought to zero: a month the payer owes takes a positive portion, a month owed *to* the payer a negative one, and any surplus lands on the newest covered month. A payment short of its covered span pays the oldest months first, leaving the newest ones standing rather than swinging one against the payer. Because rent in the covered months is usually already settled, their residuals may run toward the payer — so a covered span routinely runs both ways, and a payment sized to that span's net settles all of it. Portion amounts are therefore signed, and they sum to the settlement amount exactly.
- A **waiver** is a settlement portioned across the waived year's months.
- A payment recorded with no coverage defaults to one portion at its `settled_at` month.

Derived numbers, all computed in Python and served precomputed and direction-resolved (the UI does no arithmetic):

- **Month balance** = net of its charges' shares − portions allocated to it.
- **Year balance** = sum of its month balances. The Settle Up page shows one year at a time; no all-time figure appears anywhere on it. A January transfer whose portions cover the previous December counts toward the old year.
- Display math is purely additive: every dollar is allocated to a month when the settlement is recorded, and portions are never reallocated afterward.
- Multiple payments per month are first-class, and payments are not bound to when they were sent: a rent transfer on the 1st, a skipped month, and one catch-up lump all take their meaning from the portions they record.

**Examples**:
- Alice pays $100 dinner, tagged `shared` (no sXX → 50/50): Alice's share $50, Bob's share $50. Bob owes Alice $50.
- Bob pays $200 rent, tagged `shared, s70`: Bob's share $140, Alice's share $60. Alice owes Bob $60.
- Alice pays $30 for Bob's parking ticket, tagged `bob` (spotted → 0%): Alice's share $0, Bob's share $30. Bob owes Alice $30.
- Alice pays $60 for her own concert ticket, tagged `household`: payer_percentage=100, so this does NOT enter settlement. Nobody owes anyone. (It does count toward the Lifestyle budget because `household=true`.)

## Transaction Classification

Transaction classification uses two orthogonal fields — one for settlement, one for budget:

- **`payer_percentage: int`** (0-100, always set, default 100) — the payer's share of this expense. Determines settlement math. The other person's share is always `100 - payer_percentage`, except on an advance (see "Advances and repayments").
- **`household: bool`** (default false) — whether this transaction is relevant to the couple's shared life. Determines budget inclusion.

Neither field implies the other. A transaction can be household without being split (concert you attended together but paid separately), or split without being household (unusual, but the fields are independent).

| Type | `household` | `payer_percentage` | Settlement? | Budget? |
|---|---|---|---|---|
| Personal | false | 100 | No | Only if category has `include_personal` |
| Shared | true | 1-99 | Yes (split) | Yes |
| Spotted | false | 0 | Yes (100% reimbursement) | Beneficiary's personal (not household) |
| Household (no split) | true | 100 | No | Yes |

**Spotted**: One person pays for something that is entirely the other person's expense — their subscription, their parking ticket, a hat they forgot their wallet for. The payer fronts the money and gets 100% back at settlement. It's the beneficiary's personal spending — a debt, not a household expense — so it never counts toward the household budget.

**Confirmed definitions** (2026-07-02): *household* = something the couple did together, regardless of who paid. *Personal* = not household — spending for yourself. *Spotted* = personal spending where one partner paid for the other; it attributes to the beneficiary's personal spending. *Settlement* is orthogonal to all of it: any `payer_percentage < 100` transaction enters settlement math, household or not — if Bob pays for Alice, Alice pays it back either way.

**Household (no split)**: An expense relevant to the couple's shared life but paid individually — concert tickets bought separately for a show they attend together, or groceries one person picked up but isn't splitting. Tagged `household` (or `shared, s100`) in Monarch. No settlement impact, but counts toward the shared budget.

### Joint accounts

A **joint account** is an `Account` that both partners fund. Its rows have no payer (`payer_person_id` is null) and are never one person's personal spending.

- **Source**: Monarch (maintainer's decision, 2026-10-15). A partner marks an `Account` label seen in uploads as joint in Upload → Accounts. Both partners' exports of that account then resolve to the same account: its id is a uuid5 of a fixed namespace and the label.
- **Marking** re-keys the rows both partners already imported under the label, through the same transform as importing (`as_joint_row` in `src/domain/joint.py`): payer cleared, `household=true`, out of settlement (`is_settlement` cleared too), 50/50 default shares (a hand-set split carries into the row's owner shares), and a deposit's depositor matched from its text. Natural-key twins from both partners collapse to one row, keeping the older upload's; in-app edits on the dropped twin are lost, and the confirm dialog says so. **Unmarking** reverses by upload provenance: each row returns to its uploader, `household=true`, with a carried split back as the uploader's `payer_percentage`. A mark→unmark round trip therefore restores `household=true` and a hand-set split; a row that was personal before marking comes back household. Both refuse when an affected month is finalized.
- **Importing**: rows on a joint label import with no payer, `household=true`, and outside settlement. A re-import removes only the joint rows the uploader's own uploads imported: a file that does not name the joint account removes nothing from it, and a partner's file never removes a row the other partner imported.
- **Lenses**: a joint row counts under the household lens in full and under each person's lens by their share. It never enters settlement math, so "missing upload" logic (which reads the uploader) is unchanged. Which joint rows count as spending stays the maintainer's call via `is_excluded` and transfer-kind groups.
- **Depositor**: a credit into a joint account carries `depositor_person_id`, set at import or marking when the row's merchant, statement, or notes text names exactly one person, else unassigned; either partner can set it by hand. A deposit with a depositor is the depositor's money: it splits 100/0 to them whatever its owner shares, and the House activity lists it as a deposit even in a transfer-kind category.
- **Owner shares**: a row's `owner_shares` override sets the per-person split of a joint row; without one it is 50/50. Hand-set depositor and owner shares survive re-imports.
- **Natural key**: (date, amount, account_id, original statement, occurrence). Personal account ids already encode owner and label, so no existing row changed identity.

### Advances and repayments

Three kinds of row pay for shared things, and each has one place in the model:

| Row | Marked by | Spending | Settlement | The joint account owes | Unspent deposits | `share:` and `loan:` labels |
|---|---|---|---|---|---|---|
| Joint purchase | A joint account's row | Once, by owner shares | Never | No change | Down, by owner shares | Count, by owner shares |
| **Advance** | A personal row tagged `joint` | Once, half each | Never | Up | No change | Count, half each |
| **Repayment** | A joint row labelled `repays:<name>` | Never, whatever its category | Never | Down | Down, by owner shares | Never count |

An **advance** is a purchase that a person paid from a personal account and the joint account should pay for: an appliance on Alice's card, a contractor Bob paid in cash. The debt runs from the joint account to the payer, never between the partners. Tag it whether or not it has been repaid.

- **What the joint account owes** each person is their advances, less refunds, less their repayments (`src/domain/advances.py`; computed, never stored). One repayment can cover many advances, so rows are not matched one to one. Below zero, the joint account repaid too much. The Ownership page shows it.
- **An advance needs a spending category.** One filed as a card payment or transfer is neither spending nor owed, and the upload preview lists it. A `share:` or `loan:` label on it still applies, as those ignore the category.
- **The tag decides the split.** `with_advance_split` sets `household=true` and `payer_percentage=100` wherever a row can become an advance: at import, on an edit in the app, and when an account is unmarked. A payer split on an advance is refused. Removing the tag does not restore the split from before it, so set the split again.
- **A `repays:` label names one of the couple** by the slug of their name (`repays:jose` for José), and a row takes one. An edit in the app that names anyone else, or both, is refused; an import keeps an unknown name, and it counts for nobody.
- **Money sent back** after an overpayment takes the same `repays:` label. It reverses the repayment and is no deposit.
- **Half each is an assumption** for ownership, as with refunds: the owners have not decided how money that is never repaid counts. Until they do, a payment meant as one owner's own contribution to the home should not be tagged `joint`; tag it `household` with its `share:` label, which credits the payer in full.

### Shares

`owner_shares(tx, person_ids)` in `src/domain/splits.py` is the one computation of every row's per-person percentages: personal rows from payer and `payer_percentage`; an advance 50/50 (see "Advances and repayments"); a joint deposit (amount > 0) with a depositor 100/0 to the depositor; other joint rows from the `owner_shares` override, else 50/50. `share_amounts` splits an amount exactly: the first owner rounds half-up, the second takes the remainder, so shares always sum to the amount. Every reader uses these; personal figures are unchanged. Transfer- and income-kind rows have no shares, except a joint deposit with a depositor, which is the depositor's. Listed rows get their shares once, in the application (`row_shares` in `src/application/use_cases/_shared/transaction_reads.py`); a row whose payer, depositor, or owners are not the couple lists with no shares and logs a warning instead of failing the read. The Read API (`docs/ext-api.md`) gives every row its split, transfer and income rows included, through `ledger_shares` in the same module: amounts carry the row's sign (`signed_share_amounts`), so they sum to the row's amount.

### Sources and pots

Pots and sources are `pot:` and `source:` labels on joint rows, computed and never stored (`src/domain/pots.py`; see "Why adjustments are computed, not stored").

- **Pot balance**: the sum of signed amounts of the rows tagged `pot:<name>`, across joint deposits, joint payments, and pot-to-pot transfer legs. Rows without a pot tag fall in an "Unassigned" pot.
- **Transfers**: transfer-kind rows count in pot balances, so a pot-to-pot transfer moves balance between pots, but never count as payments.
- **Source**: `source:own` or `source:gift` on a deposit; own when absent.
- **Per owner**: deposits (own vs gift), their share of joint spending payments (by `owner_shares`), and unspent = deposits − share of payments. Money in with no depositor in a spending category is a refund: it takes each owner's share off their share of payments.
- **Excluded rows**: an excluded row counts nowhere: in no pot balance, deposit, or payment.

### Transfers and income

A category **group** carries a `kind`: `expense` (the default, spending), `transfer` (money movement between the couple's own accounts — credit card payments, account transfers, balance adjustments), or `income` (money coming in — paychecks, dividends; v1.13.3). Monarch types its own groups this way, but its CSV export drops the type, so the app re-declares it on the group. The seeded "Transfer" group is `transfer` and the seeded "Income" group is `income`; the migrations that introduced each kind mark any existing group with that name the same way.

Rows in a transfer- or income-kind category:

- **Never count as spending.** A card payment pays for purchases that were already counted when they hit the card; counting the payment counts them twice. A paycheck is money in, and under a person's lens (which nets refunds) it would otherwise read as a large negative expense. Both legs (the checking-side debit and the card-side credit) are dropped from Budget, Dashboard, Insights, and reconciliation summaries, in every scope.
- **Never enter settlement math.** Same reach as `is_excluded`. The Venmo legs of a rent transfer are already `is_settlement`; they stay findable as settlement candidates because the candidate finder is deliberately not filtered by kind.
- **Stay visible.** The Transactions page lists them under the "All" scope with a "Transfer" or "Income" badge and leaves them out of the header-card totals. The Household / Personal / Spotted scopes are spending lenses and omit them.
- **Carry no budget.** Transfer and income groups get no Budget rows; saving a budget on one is rejected, and a group with budgets cannot be flipped away from `expense` until they are removed.

The rule is evaluated at read time from the category → group mapping (`exclude_non_spending` in `src/domain/filters.py`, applied once in `src/application/use_cases/_shared/transaction_reads.py` — the only module that reads transaction lists; a grep gate enforces it), never stamped on rows at import — so moving a category between groups in Settings corrects history too. The per-row levers (`is_settlement`, `is_excluded`) remain for individual exceptions. A transfer that is really an expense (paying down an old balance that was never tracked) is fixed by changing that row's category to a spending category. Note that "Uncategorized" is both the synthetic group for unmapped categories and a real Monarch category; the kind rule only ever looks at a category's mapped group.

### Spending lenses

Budget, Insights, and the Dashboard all compute "spending" through one domain module, `src/domain/spending_lens.py`: one lens per view and one accumulator behind them. A lens says which rows count, how much each contributes, and whose personal spending a non-household row is. `compute_breakdowns` is the single accumulator behind every per-category figure. For the same rows the three pages agree exactly, with one deliberate exception: Budget's household view additionally admits personal rows in `include_personal` categories (US-BUDGET-4), which Insights and the Dashboard never do — so a household group can read higher on Budget by exactly those rows (pinned in `tests/unit/domain/test_spending_parity.py`).

| Lens | Rows | Contribution | `personal_amounts` key |
|---|---|---|---|
| Household | `household=true`, plus personal rows in `include_personal` categories | full signed amount | the payer (opted-in categories only) |
| Personal (one person) | any row where that person's share is nonzero | their signed share | the viewer |
| Split (reconcile only) | `payer_percentage < 100`, household or not | full signed amount | none |
| All rows (Dashboard "all" scope) | every reconciliation-relevant row, household or not | full signed amount | the payer (household + personal partition the total) |

Each lens also names a row's **flow source** for the Insights Sankey: full-amount lenses answer with the payer (`payer`); a person's lens answers with the kind of claim they have on the row — `household_share` (their share of a household row), `personal` (a non-household row they paid), or `spotted_for_me` (a non-household row their partner paid that they owe part of). `compute_spending_flow` in `src/domain/insights.py` accumulates (source, category) cells for a month or a year to date; the cells sum to the lens total, so the flow chart, the donut, and the group table on Insights all agree with the headline.

Consequences of the personal rule: a household row where the viewer's share is $0 belongs to the **household view only**. If both partners buy their own concert ticket and tag it `household`, the household view shows both tickets and each partner's personal view shows only their own. A row the partner spotted for the viewer is the viewer's personal spending. Refunds net under every lens (the signed-amount convention): an expense adds, a refund subtracts, so a refund-heavy month can go negative.

### Settlement vs. budget

Settlement and budget are separate concerns:

- **Settlement**: Any transaction with `payer_percentage < 100` enters reconciliation math. The split determines each person's share. The `household` flag is irrelevant to settlement.
- **Budget**: The household lens — any transaction with `household=true` counts toward its category group's budget. Additionally, individual categories can be configured with `include_personal=true` to also count personal (`household=false`) transactions in that category's budget totals. This lets the couple track total spending in categories like Groceries across both people, even when some purchases weren't tagged as household.

## User Identity

Two named people. Each signs in on their own laptop with a password, or with a linked Apple ID; the session is a 7-day cookie, and the identity is held in memory only.

- **Session number**: each person has a `session_version`, and a session cookie is valid only while it carries that number. Raising it ends every session the person has, forgets their known devices (see Known device), and unlinks the person's Apple ID: whoever else signed in as the person loses that, and the person links Apple again with their password. Service tokens are not touched, so an unattended job keeps working; revoke a token on the Settings page. It rises when the person changes their password (the device that made the change gets a new cookie), when their partner resets their password, when an operator resets it with `src/cli.py reset-password`, and when they choose "Log out everywhere". Each rise locks the person's row, so two at once both count. A cookie from before session numbers existed counts as number 0. A live-update stream opened before the rise keeps receiving change notices (entity names only) until it reconnects, and the reconnect is refused.
- **Partner reset**: either person can set the other's password, after entering their own.
- **Apple ID**: linking one adds a way to sign in, so it takes the person's password, not only their session, and counts against the password limit. A password change, a partner or operator reset, and "Log out everywhere" each unlink it, so an Apple ID someone else linked never outlasts them. Settings, under Security, shows whether one is linked, with Unlink.
- **Known device**: a login (password or Apple) or a password change marks the device known for that person with a signed cookie, renewed each time and lasting 90 days from the last renewal. It is bound to the person's session number, so anything that ends their sessions also forgets every device, except the device that changed the password, and a device that was already known when it chose "Log out everywhere". Nothing but a password or Apple at that moment makes a device known. One cookie serves the browser, so on a browser both partners use, each login replaces the other's.
- **Password limit**: every password check counts, right or wrong: logins, and checks of a signed-in person's own password (changing it, resetting the partner's, linking an Apple ID, creating or rotating a service token). A device not known for the name meets three budgets in each 15-minute window: 10 per name from one network address, 30 per address, and 50 per name across all addresses. An IPv6 address counts as its /64. A person's own known device skips those and meets only its own budget of 20, so no stranger, even one sharing the person's address, can keep them out on a device they have logged in on before.
- **Locked out on every device**: the 50-per-name budget can be spent by anyone, since the login page lists the names. A person with no known device can then be kept out of every device for as long as the stranger keeps trying. A partner reset or an operator reset leaves the person with no known device and no Apple ID, by design: it ends whatever access someone else had. The ways back in: waiting for the stranger to stop, or an operator restart of the app, which clears every count. A password change keeps the device that made it known, and so does "Log out everywhere" on a device that was already known, so the person can log back in there.
- **No sign-up**: the couple's setup creates both people with passwords. An Apple ID only signs in a person who linked it; it never creates one. A lost password is reset by the partner, or with `src/cli.py reset-password`.

## Category Groups

Monarch Money has ~75 transaction categories (e.g., "Groceries & Home Supplies", "Dining Out", "Coffee Shops & Treats"). These roll up into ~12 **category groups** for budget tracking and reconciliation summaries:

- **Food & Dining**: Groceries, dining out, fast food, coffee, food delivery
- **Home Expenses**: Rent, water, gas & electric, internet, phone, other home expenses
- **Auto & Transport**: Gas, parking & tolls, insurance, ride shares, public transit
- **Travel**: Flights, hotels & Airbnb, rental cars, travel transportation
- **Playa**: Food, medical, supplies, hikes & walks, fun stuff
- **Shopping**: Clothing, house things, plants & garden, electronics
- **Health & Wellness**: Medical, fitness, personal care, supplements, therapy
- **Lifestyle**: Movies, streaming, concerts, apps & subscriptions, news, alcohol & bars
- **Festivals**: Infrastructure, tickets, consumables, outfits, transportation
- **Gifts & Donations**: Charity, gifts
- **Financial**: Loans, fees, cash & ATM, taxes
- **Transfer** (kind `transfer`): Transfer, credit card payment, balance adjustment — money movement, not spending
- **Income** (kind `income`): Paychecks, interest, dividends, business income — money in, not spending
- **Rent**: Rent alone, so the couple's largest split has its own line
- **Work** and **Professional**: Work reimbursable expenses; coding tools and networking
- **Other**, **Business**, **Children**, **Education**: Monarch's remaining default groups, seeded so a new category never lands unmapped

Each Monarch category maps to exactly one group. The mapping is seeded once, only when the database has no groups at all, and can be updated via the app as new categories appear.

Two fixtures back that seed:

- `src/application/use_cases/seed_data/category_groups.json` — committed. Monarch's 15 default groups and their standard categories, deliberately generic. This is what a fresh database gets: a new environment, a CI branch, or anyone else running the project.
- `data/category_groups.json` — gitignored, and takes precedence when it exists. This household's own Monarch taxonomy (last reconciled 2026-09-05), including groups that mean nothing to anyone else (Playa, Festivals). It lives on the couple's laptops and is deliberately absent from the repository and the deployed image.

Seeding never touches an existing database, so neither fixture can alter a taxonomy already in use.

## Category Group Budgets

Monthly budget limits per **category group** (not individual category). Each budget is a simple per-month amount identified by `year` + `month` — no cascading effective dates.

**Household vs personal budgets**: Household budgets use `person_id=NULL` and are shared — editable by either partner. Personal budgets use the authenticated user's `person_id` and are private per-person. The two are completely separate views controlled by a scope toggle.

The couple reviews budgets together once a month. The system supports two views:

- **Monthly**: Current month's spending vs. the monthly budget amount per group.
- **Year-to-date (YTD)**: Cumulative spending from January through the current month vs. the YTD budget (sum of individual monthly amounts where a budget was set). A month with no budget record contributes $0 to the YTD total.

The per-group **average per month** hint divides the group's net spending by the number of months through the viewed month that have any row under the view's lens (any group, expense or refund); months with no rows at all — typically not yet uploaded — do not dilute it, while a refund-only month counts as a month.

## Co-owned home

The couple's home as a co-owned asset with a capital account per owner (v1.15.4). Generic: the household's rules and figures are data entered in the app.

- **Asset**: settings are data, one per couple (`co_owned_assets`; `src/domain/entities/co_owned_asset.py`). It holds the home's name, which contribution kinds qualify toward shares, the necessary-repair threshold, and the bank balance last read from the bank with its date (both or neither). Saved from Ownership → House setup. The bank balance stands beside the Set aside total, with the difference bank − total of the pots; no balance is kept per pot.
- **Share credits**: tag a row `share:<kind>`, kind one of `closing`, `loan-interest`, `loan-principal`, `property-tax`, `insurance`, `repair`, `agreed-work`, `none`. A row credits each owner with their share of its amount (`owner_shares`/`share_amounts`, see "Shares"; a personal `s100` or `household` row credits the payer in full) when its kind is in the asset's qualifying kinds. `repair` credits only at or above the threshold. `none`, no tag, or an untagged 50/50 utility bill credits nothing.
- **Computed, never stored** (`src/domain/capital.py`), for the reasons in "Why adjustments are computed, not stored". Capital account = sum of credits through a month; share % = an owner's capital ÷ both totals, rounded half-up to 0.1, with the last owner taking 100 minus the others. Each month's capital is the credits through that month, which the Shares chart plots. Every House section counts the rows dated through the page's as-of date.
- **The tag is the only lever.** Unlike spending math, credits ignore `is_excluded`, `is_settlement`, `household`, and category kind: a closing wire is often transfer-kind, and the tag states intent.
- **Refunds**: a refund (positive amount) carrying a share tag reduces the credit. This is an assumption; the owners have not decided whether refunds reduce credits (spec: undecided). One test pins it, so reversing it is a local change.
- **Manual entries**: a contribution that never passes through an imported account (closing through escrow, a premium paid before the accounts opened) is entered by hand as a row in a hand-entered joint-kind account (default name "Escrow"): no payer, excluded from spending and settlement, with its `share:` tag, a document reference, and a synthetic upload (importer `manual`) hidden from Upload history. Shares therefore have one computation path. Deleting the row removes the credit. A payment already in an owner's Monarch import is tagged there, never entered twice.
- **The hand-entered account holds only hand-entered rows.** An account is hand-entered when its manual upload exists. Its name must not be an imported account's label, personal or joint. It cannot be unmarked (no partner imported its rows) or marked joint, and it is no import target: a Monarch account of the same name imports as the uploader's personal account. The rows' category, "House contribution", is added on first use in the transfer-kind group when one exists, since money moved into the home is no spending; otherwise it stays unmapped.

### Loans

A loan (v1.15.5) is recorded by hand (`src/domain/loans.py`, entity `Loan`): name, lender, kind (interest-only, `interest_only`, or amortizing, `amortizing`), principal, annual rate, scheduled payment, term, first due date, and a statement balance with its date. Money and dates are stored as strings.

- **`loan:<slug>` label**: a payment row links to a loan by this label; the slug derives from the loan's name. It is the only link.
- **Balance rule** (decided with the maintainer): current balance = the statement balance minus the principal part of payments linked to the loan and dated after the statement date. A linked payment also tagged `share:loan-principal` is all principal, on either kind, so an extra principal payment is charged no interest. Any other payment: on an interest-only loan it is all interest; on an amortizing loan it splits into interest (balance x annual rate / 12, to the cent) and principal (the rest).
- **Replace, not edit**: a refinance replaces the loan; the old one closes and points to its replacement, keeping its history. A loan can also be closed, on any date (a bridge loan is often paid off before its first due date). Closing or replacing deletes the loan's unpaid payment obligations due after the closing date, and any `pays_from` or notes edited on them by hand go with them. There is no edit of a loan's terms (no update-terms use case), so a typo on a fresh loan is fixed by deleting and re-creating it; delete refuses once payments or obligations exist, or once the loan has replaced another. The one in-place edit is a new statement balance, which re-anchors the balance.
- **Owner parts**: each owner's part of the scheduled payment follows their shares (see "Shares") of the most recent linked payment, and is 50/50 before the first one.
- **Next due**: the loan's earliest unpaid payment obligation, late ones included; without one, the first scheduled date from the first day of the as-of month that no payment obligation covers. None once the loan is closed, or its term has run out with nothing unpaid.
- Balances are computed from the rows, never stored beyond the statement anchor.

### Obligations

An obligation (v1.15.5; `src/domain/obligations.py`) is something that comes due: a property-tax installment, insurance renewal, loan payment, or other bill. It has an amount, a due date, a later delinquency date where one exists, the pot or account that pays it, and an estimate flag.

- **Estimate**: set until the bill arrives; updating the obligation replaces the estimate with the billed amount.
- **Status** is computed: paid when linked to its payment row; late when unpaid past the delinquency date (the due date when there is none); otherwise due.
- **Candidates**: "Mark paid" offers money-out rows from 14 days before the due date to 45 after, scored 3 for an amount within $1 or 2%, 2 for a date within a week of the due date (1 within 30 days), and 2 for the obligation's loan tag. A row that already pays another obligation is left out. The owner picks one to link; a row that is money in or already pays another obligation is refused.
- **Removed rows**: when a re-import or a deleted hand-entered row removes the row that paid an obligation, the obligation is unpaid again and the removal warns.
- **Generated loan payments**: "Add the next N payments" creates a loan's monthly obligations from its terms. It only adds months after the latest existing payment obligation of the loan, from the first day of the current month, skipping months that already have one.
- **Upcoming** lists the unpaid obligations in due order. A pot that cannot cover an obligation shows the shortfall, cumulative in due order: earlier unpaid obligations paid from the same pot are taken out first.

## Home vocabulary

Home holds the household's projects, tasks, decisions, people and firms, and places. It has no money figures. One noun per concept in tables, code, APIs, agent tools, export. The item ref prefix `W-` stays.

| Concept | Noun | Page word |
|---|---|---|
| the section | `home` | Home |
| project, task, decision, option | `item` (with `type`) | Project, Task, Decision, Option |
| B must finish before A | `blocker` | Comes after, Blocks |
| a dated fact on an item | `item_date` | Start, Finish (Due on a task), Booked, Started |
| an item at a place | `item_place` | Place |
| person, firm, agency, group, agent | `party` | People and firms |
| place | `place` | Place |
| phase | `phase` | Phase |
| a thought from the daily notice | `capture` | Inbox (the list) |
| the change record | `change` | History |
| the daily notice | `notice` | Daily notice |

**Order.** Every item has a `position`, its place in its group, from 0. A project's group is its phase and priority (none of either is a group too); any other item's group is its parent. A group holds every member whatever its status, with no gap and no tie. A position given is an insert, and an item that enters a group goes last unless the write gives a place. The change record has the moved item's change only: the items that shift get a new number and no change.

Tables: `items`, `item_dates`, `item_former_ids`, `item_blockers`, `item_places`, `phases`, `captures`, `parties`, `places`, `changes`, `notice_events`.

## Accounting Concepts Mapping

Couplefins vocabulary mapped to standard accounting terms:

| Couplefins Term | Accounting Equivalent | Notes |
|---|---|---|
| Transaction | Source Document / Bank Statement Line | Imported from Monarch CSV |
| Person | Account Holder | Implicit account — each person accumulates a running balance |
| Upload | Batch Import / Document Provenance | Audit trail for data ingestion. Records the importer that read the file and the file's SHA-256 |
| Account | Bank / Card Account | Where a transaction's money moved. Personal (one owner) or joint (both owners, no single owner). Every transaction has one; an import creates one per new source account label (v1.15.0). A joint account is created by marking a label joint (v1.15.2) |
| ReconciliationPeriod | Transaction Lock | Freezes a month's data (uploads/edits rejected) — not a balance scope; settlements covering the month can still be recorded |
| CategoryGroup | Chart of Accounts (level 1) | Reporting hierarchy |
| CategoryMapping | Posting Rule | Routes categories to groups |
| Adjustment (v0.3.x) | Correcting Entry (Reversal pattern) | Offsetting entries for accurate per-person spend |
| Settlement | Payment with recorded coverage | Records that Person A paid Person B (amount, method, notes) plus a list of (year, month, amount) portions summing to the amount — the exact months the payment covers, allocated at record time and stored. Linked transfer transactions excluded from reconciliation. |
| `payer_percentage` | Allocation Rule / Split Ratio | Determines each person's share (0-100, always set). Settlement: any transaction where `payer_percentage < 100` |
| `household` | Expense Classification | Per-transaction flag — "relevant to the couple's shared life." Set by `shared`, `split`, or `household` tags (person-name tags do NOT set it — spotted is the beneficiary's personal spending) |
| `depositor_person_id` | Contributor of record | Who deposited a credit into a joint account; matched from the row's text at import, else unassigned (v1.15.2) |
| `pot:` tag | Fund / sub-account label | Names the pot a joint row belongs to; the pot's balance is computed from its rows, never stored (v1.15.3) |
| `source:` tag | Capital source of a contribution | Marks a deposit as the owner's own money or a gift to them (v1.15.3) |
| CoOwnedAsset | Partners' capital accounts | The home, its qualifying kinds and repair threshold; each owner's capital is computed from tagged rows, never stored (v1.15.4) |
| `share:` tag | Capital-contribution posting rule | Routes a row's amount to the owners' capital accounts by kind; the tag is the only lever (v1.15.4) |
| Manual entry | Journal entry with document reference | A hand-entered credit row in a joint-kind account, carrying a document reference (v1.15.4) |
| Loan | Note payable with a statement anchor | Terms entered by hand; balance = statement balance minus principal paid since the statement date; replaced at a refinance, never edited (v1.15.5) |
| Obligation | Scheduled liability | Due and delinquent dates, estimate vs billed; status computed from its linked payment row (v1.15.5) |
| `loan:` tag | Payment-application rule | Links a payment row to a loan; with `share:loan-principal` or the amortization split it decides the principal applied (v1.15.5) |
| `include_personal` | Budget Scope Flag | Per-category toggle to also include personal (non-household) transactions in budget totals |
| `CategoryGroup.kind` | Account Type (expense vs. transfer/contra) | `expense` groups are spending; `transfer` groups are money movement between own accounts, excluded from spending, budgets, and settlement |
| `is_finalized` | Period Close | Prevents modification of a month's transactions after agreement; settlements covering the month stay possible |
| TransactionEdit | Audit Log Entry | Records post-upload changes to a transaction (field, old value, new value, timestamp) |

### Signed-amount convention

Amounts follow the Monarch CSV convention: **negative = expense, positive = income/refund**. This carries through the entire stack — domain entities, reconciliation computations, and future Monarch CSV export. No unsigned-amount + debit/credit translation layer.

### Why no double-entry bookkeeping

With exactly two people, every credit to one is a debit to the other. The zero-sum invariant is guaranteed by construction — there is no third party who could break the balance. A full double-entry ledger (accounts, journal entries, book entries) would triple persistence complexity for zero correctness gain.

### Why adjustments are computed, not stored

Reconciliation summaries and adjustment entries are derived on-the-fly from source transactions. With ~100-200 transactions/month, full-scan computation is instant. Storing computed data would create cache-invalidation problems when source transactions change (re-uploads, corrections).
