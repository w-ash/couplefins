# Changelog

All notable changes to this project are documented here, following
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

This project uses the `release-per-ship` mode: every shipped version gets a
dated entry here, a version bump, and a `vX.Y.Z` tag, which is what triggers a
deploy. There is no `[Unreleased]` section.

Versions before 1.14.0 predate this file. Their scope is recorded per series in
`docs/backlog/completed/` and in the version matrix in `docs/backlog/README.md`.

## [1.15.6] - 2026-12-09

### Added

- Sign in with Apple. Link your Apple ID under Account → Security, then use "Sign in with Apple" on the login page. An Apple ID nobody has linked cannot log in.

### Changed

- The app lives at couplefins.com. `www.couplefins.com` and `couplefins.fly.dev` redirect there, so each person keeps one login.

## [1.15.5] - 2026-10-17

### Added

- Loans. In House → Loans, record a loan (lender, interest-only or amortizing, principal, rate, payment, term, first due date) with a statement balance. Tag payment rows `loan:<name>`: the balance is the statement balance minus the principal paid since, so it matches the servicer's statement. An interest-only loan moves only with a payment also tagged `share:loan-principal`; an amortizing loan splits each payment into interest and principal. A refinance replaces the loan and keeps the old one's history; a new statement balance re-anchors.
- Upcoming obligations. Record property-tax installments, insurance renewals, loan payments, and other bills with a due date, a later delinquency date, the paying pot, and an estimate flag until the bill arrives. Status is due, paid (linked to its payment row, from suggested candidates), or late. A pot that cannot cover what is due shows the shortfall. "Add the next N payments" generates a loan's monthly obligations.
- The House page is fully real once the home is set up: Loans and Upcoming show real figures and the example notice is gone.

## [1.15.4] - 2026-10-16

### Added

- House settings. In Settings → House, set the home's name, which contribution kinds count toward shares, the necessary-repair threshold, and the bank balance last read from the bank with its date.
- Owner shares. Tag a row `share:closing`, `share:loan-interest`, `share:loan-principal`, `share:property-tax`, `share:insurance`, `share:repair`, `share:agreed-work`, or `share:none`: each owner is credited with their share of it, and the House page shows real Put in and Shares. Nothing is stored; the tag is the only lever, and a refund carrying a share tag reduces the credit.
- Record a credit. On the House page, enter a contribution that never passed through an imported account (closing through escrow, an early premium) with its owner split, kind, and document reference. It counts toward shares only, never settlement or budgets, and can be deleted.
- Chat can read the House summary.

## [1.15.3] - 2026-10-15

### Added

- Labels. A tag like `line:mortgage` is a label: it never changes a split, and an import never removes one, whether it came from Monarch or the app. Remove or rename a label in the app's tag editor.
- Pots and sources on the House page. Tag joint rows `pot:<name>` and deposits `source:own` or `source:gift`: Set aside lists each pot's balance (rows with no pot fall in "Unassigned") and each owner's deposits, share of payments, and unspent deposits.
- `tag_prefix` on `GET /reconciliation` and the chat transaction search returns only rows carrying a tag in that namespace.

## [1.15.2] - 2026-10-15

### Added

- Joint accounts. In Settings → Accounts, mark a Monarch account joint: rows both of you already imported under it lose their payer, split 50/50, leave settlement, and collapse to one row where both exports held the same transaction. Unmarking reverses it. Later uploads import joint rows the same way, and a file that omits the account removes nothing from it.
- Joint rows show a "Joint · account" badge on Transactions, and an owner-shares editor (two percentages that sum to 100, reset to 50/50) replaces the split editor. They count in full toward the household and by share toward each person; Insights shows them as a "Joint accounts" source.
- Deposits into a joint account record who made them, matched from the row's text, with an "Unassigned deposits" chip and a picker for the rest.
- The House page's Recent activity now shows real joint-account rows instead of examples.

### Changed

- Transactions are identified by account rather than payer, which joint rows need. No figure changes.

## [1.15.1] - 2026-10-15

### Added

- A House page for the co-owned home: what each owner has put in, shares now and over time, loans, upcoming obligations, set-aside buckets, and recent joint-account activity. It shows example figures for Alice and Bob, and says so, until the data behind each section is built.

## [1.15.0] - 2026-10-12

### Added

- Every transaction belongs to an account. Existing rows were assigned to one personal account per person per Monarch account name, so no figure changes. This is the groundwork for importing joint bank accounts.

### Changed

- Updated every dependency to its latest stable release, except vitest (4.x), msw (2.x) and jsdom (29.x), whose newer majors don't yet work with the rest of the test stack.

## [1.14.3] - 2026-09-06

### Changed

- Settlement History reads as a table: one row per payment or waiver, stating the months it covers, who paid, when and how, and the amount. A monthly rent transfer previously repeated its own amount four times and its method three times across a card and two mirrored bank legs.
- A settlement covering several months, or carrying a note, expands to show the amount allocated to each month. A payment covering one month no longer restates that amount beside the month name.
- A settlement's linked bank transfers are now reached from its row, which states how many there are and opens the dialog that lists them with the option to unlink.

## [1.14.2] - 2026-09-06

### Changed

- Insights and Budget open on the latest month that has spending instead of the current calendar month, so neither page is blank until the month's CSVs are uploaded. Naming a month still wins, and naming only a year opens on that year's latest month with spending.

### Fixed

- Chat replies no longer fail on conversations containing thinking, web-search or code-sandbox steps. Prompt caching is left to the API, which skips the blocks that cannot carry a cache marker instead of the app guessing at them one production error at a time.
- The chat panel is usable again after pressing Stop. Stopping a reply left the composer disabled and every send blocked, because aborting the stream never cleared the streaming flag — the only way out was starting a new conversation.
- Insights' year-to-date now ends at the month being viewed in every year, matching its own "Jan–Mar" label, the year it compares against, and the year-to-date on Budget and the Dashboard. Viewing a past month previously showed that whole year's spending under a label naming only part of it.

## [1.14.1] - 2026-09-06

### Fixed

- Settle a catch-up payment against the net of the months it covers. A payment covering months that run in opposite directions now brings every one of them to zero, instead of clearing the oldest few and leaving the rest untouched once the money ran out.

## [1.14.0] - 2026-09-06

### Added

- Serve the app at a URL instead of only on each laptop, hosted on Fly.io.
- Serve the built frontend from the API's own origin, so one process is the whole app.
- Add `/api/v1/health/live`, a database-free probe for the hosting platform's health check.
- Make the rotating log file opt-in via `LOGGING__FILE_PATH`; unset means stdout only.
- Seed a fresh database with Monarch's default category groups, so a new environment starts with a usable taxonomy. A gitignored `data/category_groups.json` still takes precedence where one exists.

### Fixed

- Target the configured database when running `alembic` from the command line, instead of always localhost.
- Resolve the migrations directory absolutely, so migrations run from any working directory.
