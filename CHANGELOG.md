# Changelog

All notable changes to this project are documented here, following
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

This project uses the `release-per-ship` mode: every shipped version gets a
dated entry here, a version bump, and a `vX.Y.Z` tag, which is what triggers a
deploy. There is no `[Unreleased]` section.

Versions before 1.14.0 predate this file. Their scope is recorded per series in
`docs/backlog/completed/` and in the version matrix in `docs/backlog/README.md`.

## [1.21.1] - 2026-12-31

### Added

- `reopen_decision`, an agent tool that reopens a decided or final decision when one of you asks for it. The agent must quote your words in its why, which the history keeps, and a dry run first lists the options and work that would open again. One Undo on the review page takes the whole reopening back, unless the choice has changed since.

### Changed

- When an agent's plain change to a settled decision is refused, the message names `reopen_decision` and says it is only for when an owner asks.

## [1.21.0] - 2026-12-29

### Added

- The `joint` tag, for a purchase you paid for that the joint account should pay. It counts as household spending once, half in each person's own spending, and never enters Settle Up, whatever other split tags it has.
- The `repays:<name>` label, for a joint payment that pays one of you back. The payment is a transfer whatever its category, so the purchase and its payback are never both spending.
- "The joint account owes" on Ownership: what each of you paid, what came back, and what is still owed, with the rows behind each figure. It flags joint payments that may pay someone back but don't say whom.
- The upload preview warns of a purchase tagged `joint` whose category is a transfer or income, as it would count nowhere.
- `explain_joint_paybacks`, a read-only agent tool that gives the rules in `docs/advances.md`.

### Changed

- A `share:` or `loan:` label on a payment labelled `repays:` counts nothing: the purchase carries it.
- A bulk edit in the Transactions page sends its tag and field changes one after the other, no longer at once.

## [1.20.11] - 2026-12-26

### Changed

- Use Python 3.15's lazy imports, `frozendict`, and `sentinel` in place of the code that stood in for them. No page, route, or agent tool changes.

## [1.20.10] - 2026-12-26

### Added

- `end_blocker`, an agent tool that ends the blocker between two items, so that one no longer waits on the other. It takes the same why, source, label, and default dry run as `add_blocker`. The item's history shows the end, and Undo on the review page brings the blocker back. A blocker on the project above an item ends on that project; the reply says `ended` false when there was none on the item itself.

## [1.20.9] - 2026-12-25

### Fixed

- Confirm in chat works again. The change was saved, but its card offered Confirm again beside "Maximum call stack size exceeded", and the chat then sent nothing more. The card now reads Updated once the server has saved the change, and the chat goes on.
- A card says "Not known if this was saved" when you stop a confirm, or the connection or the server fails, before there is an answer. A stopped confirm read Updated whether or not it was saved.
- A card reads Cancelled only once the server has cancelled the change; when that fails, it offers Confirm and Cancel again.
- Chat says when it cannot reach the server, in place of a spinner that never ended.
- Confirming a change that has expired says so, not "An internal error occurred".

## [1.20.8] - 2026-12-24

### Changed

- Run on Python 3.15, with the web app built on Node 26 and every library at its newest stable version except jsdom, a test tool held one release back. No page, route, or agent tool changes.

## [1.20.7] - 2026-12-21

### Fixed

- The two of you always show in the same order. A change to either profile, such as a new theme or password, could swap you on every page that lists you both, Settle Up's columns among them. Each page keeps the order it shows today, and a person added later comes after.

## [1.20.6] - 2026-12-21

### Added

- `delete_item`, an agent tool that erases an item an owner says never should have been there: the item, every item under it, and their dates, blockers, places, former IDs, and history go for good. A capture filed onto one is open again. Refused while an item that stays is merged into one, replaces one, or names one as its fallback. A dry run, the default, lists what would go. Each erased item, every one under it included, keeps one `deleted` change with its ref, so a copy of the export can tell it went. Nothing undoes it; a change of mind stays a drop.

### Changed

- Rule 7 has one exception: `erase_items`, the only delete in the home records.

## [1.20.5] - 2026-12-20

### Added

- `undo_batch`, an agent tool that takes back a whole `apply_batch` in one call: every item back in its place with its type, parent, owner, pick, phase, and priority, each merge reversed, and each phase's fields back. A phase the batch added stays. When anything the batch set has changed since, or part of it was undone on the review page, nothing is undone and the refusal names each change. A dry run is the default.
- `apply_batch` answers `batch`, the id `undo_batch` takes.

### Changed

- A move's `cleared` lists a decision's `pick` when the decision becomes another type.

### Fixed

- An unmerge, made by `undo_batch`, offers no Undo on the review page; one sent is refused in words, not with a server error.

### Removed

- The recipe for taking a batch back with a second batch, from `apply_batch`'s description and the agent contract.

## [1.20.4] - 2026-12-20

### Added

- Edit where you read. Status, who, owner, dates, project, phase, priority, notes, and every other field of a project, task, or decision change in place: in their cell in the table, and in their field in the panel, on the record's page, and on a phone. A pick saves at once. A text saves with Enter, Tab, or leaving it, the browser's Back included, and Escape brings it back. Every change has an Undo, and nothing on the page moves while you edit. Cmd+Z or Ctrl+Z runs it, and takes back your typing in a text you have begun to change.
- A title is renamed in its record's header. In a table, a click on a title still opens the record.
- A record has "Show details", with its empty fields that few use: a firm due, a start, a lead time. Notes and what open work waits on always show.
- A date can be typed as "Dec 22" or "12/22", with a year or without one. With none it is the next such day, or the last one for the day a wait was asked or work started.
- A date you pick or type and then leave without its why, source, or who set it is not saved, and a message says what is missing.
- People, firms, and places are edited the same way, with two fields no page could change before: who a person or firm is reached by, and who referred them.
- Add is a field at the foot of its group: type a name, press Enter, and type the next at once, while the first is sent. Leaving it adds nothing and keeps your text, and Escape clears it. A project's steps add a task or a decision, an open decision adds an option, and a place adds a place inside it.
- Undo for your own change to a date, a person or firm, or a place, and for an item you add.

### Changed

- A click on a table cell that can be edited opens its editor. The title and every other cell open the row.
- Moving or clearing a date asks why in the date's own editor. A first date asks no why.
- "Chased today" is one press. It also clears an expected day that has passed.
- A task's record shows its finish date once, as Due.
- A person's, firm's, or place's record shows every field, set or not. Other names are parted by semicolons wherever they show.
- "Add step" is "Add task". Where a list is not grouped by project, or people not by kind, a small dialog asks for the name and that one thing.
- The Add row under Other, on People and firms, says "Add other" and adds one of that kind.
- A list adds only where the new row would show: not in a view such as Done or With work, nor while a search or a filter is on.
- On a person's or firm's record, "Add task" is a quiet line at the foot of the work, not a button. Where an Add asks for the project, it says for whom it is.
- "Is one of us" shows for a person, not for a firm or an agency.
- The line over an ungrouped list reads "Not grouped · Back to order".
- History says "Part of" and "Reach by", as the fields do.
- A record's page shows its facts in even columns, so a change to one moves no other.
- A title or a lead time the server cannot take is refused in plain words.
- For agents and the sync job: `lead_time_days` is at most 3650, null `notes` in `update_item` clears the notes, and the change log can hold an undone change of a person's to a date, a party, or a place. `docs/ext-api.md` lists these under "Before and after v1.20.4".

### Removed

- Change and Dates on a project, task, or decision, Change on a person, firm, or place, and the long Add forms. No dialog edits a field that is edited in place.
- An Add row on the list of work at a place: a new task is at no place, so it would not show there. A project that is done or dropped has none either.
- A record from its own choices for Part of, Reach by, and Referred by, and from Part of whatever is inside it.

### Fixed

- A very large lead time on work that waits on an open decision no longer stops every Home page from loading: a lead time is at most 3650 days.
- When two people move one date at the same moment, Undo brings back the right day.

## [1.20.3] - 2026-12-20

### Added

- Drag to prioritize. In Order, a row moves by its grip, by Alt+Up and Alt+Down, or from the grip's menu, which has "Move to…". A project moves within its priority or to another priority or phase; a step moves within its project or to another. This works on Projects, Tasks, Decisions, and a project's page. The row shows in its new place at once (a step sent to another project on the Projects page shows there when the save lands), and every move has an Undo.
- On Projects, a project expands to its open steps, with an Add row. Group has "Show all steps" and "Hide all steps". What you expand is kept in this browser.
- On a phone, a row that can move has a Move button, with Move up and Move down.
- A place in the order for every item, projects too (migration 0036). For agents, `position` is an insert: the server renumbers the rest. `docs/ext-api.md` lists this under "Before and after v1.20.3".

### Changed

- Projects lists each phase's projects by priority, then in the order you set.
- In a table sorted or grouped another way, the grips are grey, and "Back to order" turns dragging on again.
- `search_items` lists items in the Home pages' order, not by ref.

### Removed

- `GET /api/v1/home/outline`, which no page read, and `POST /api/v1/home/items/{id}/undo-done`: Done's Undo goes through the one undo route.

## [1.20.2.2] - 2026-12-19

### Added

- `merge_party`, an agent tool that makes two entries of one person or firm one. Everything that names the duplicate names the kept entry, done work included. The kept entry takes the duplicate's names as other names and its value for each blank field; where both have a value, the kept one's stays. A dry run lists what would move. One Undo on Agent changes, by either person, takes the whole merge back unless something it set has changed since (migration 0035).
- A merged entry's page says what it was merged into and keeps its history. The entry is in no list, picker, or export, and a write that names it is refused with the kept entry's id. `docs/ext-api.md` lists this under "Before and after v1.20.2.2".

### Changed

- In the person, firm, and place forms, other names are separated by semicolons, not commas.

### Fixed

- Saving a person, firm, or place whose other name holds a comma ("Oak Fencing, Inc.") no longer splits that name in two.

## [1.20.2.1] - 2026-12-19

### Changed

- Captures is called Inbox on screen: the page, its menu entry, its icon, and the Needs you group. Its columns read What and Added. The code, both APIs, and the agent tools still say `capture`.
- A record's notes show each line as a paragraph, with space between. A long note shows its first ten lines, with Show more and Show less.
- In the record panel, Steps comes before Notes.
- A task or decision behind a step that is not done reads "Blocked", not "After a step".
- A phase whose projects are all done or dropped leaves the Projects page, and Tasks and Decisions grouped by phase, unless the view shows a row in it. Done still lists it with its projects, and a phase with no project yet still shows.
- For agents and the sync job: a change's `channel` in the export can be `migration`, a change a migration made. `docs/ext-api.md` lists it under "Before and after v1.20.2.1".
- A write on the Home pages that names a field items do not have is refused, not ignored.

### Removed

- An item's miss cost ("A miss costs"). Each value is now a line at the end of the item's notes, "If the firm due is missed: …", recorded as a change by the app. A firm due needs only who set it, and a write that names the field is refused (migration 0034).

## [1.20.2] - 2026-12-19

### Added

- Every Home page is a full-width table: Projects, Needs you, Tasks, Decisions, People and firms, Places, Captures, and Agent changes. Each but Needs you has views as tabs (with counts, except on Agent changes), search, Filter, Group, and Columns (hide, resize, compact or comfortable rows); Needs you has search alone. A header click sorts, and "Back to order" returns. Groups fold, and the columns, rows, and folds you choose are kept in this browser.
- A row opens its record in a panel beside the list, at the record's own URL, with Back for a record opened from a field, and "Open page" for its own page. A project's, phase's, person's or firm's, and place's page lists its work in the same table.
- On a phone, Home lists rows under the tabs Projects, Needs you, Tasks, Decisions, and More, and a record opens full screen.

### Changed

- Home opens on Projects, grouped by phase. Only Needs you shows a count in the menu.
- A task's link is its own page, `/home/tasks/<id>`, in the app and in the agent's replies.
- A late decision makes its project late.
- A date shows its year only when it is more than six months away, on the Home pages and in the daily notice.
- An agent's reply after it adds or changes a person, firm, or place links that record's own page.

### Removed

- The old Home pages: the overview, and the old project, decision, People and firms, Places, and Agent changes pages.
- `GET /api/v1/home`, `/home/all`, `/home/projects/{id}/page`, and `/home/agent-changes`.
- The drawn decision tree. A decision's page lists its options with their work.

## [1.20.1] - 2026-12-18

### Added

- Reads for the new Home pages, worded and decided in Python: `GET /api/v1/home/outline`, `/home/{kind}` for tasks, projects, decisions, parties, places, captures, and review (views, search, filters, sort, groups, cursor paging), `/home/{kind}/{id}`, `/home/needs-you`, `/home/pickers`, and `/home/counts`. Each answers in under 150 ms with 600 items and 20,000 changes. The new pages arrive in 1.20.2; today's pages keep their reads.
- `scripts/bench_home.py`, a benchmark of the Home reads.
- The live Home event names the kinds and ids each write touched.

### Changed

- Home pages are faster: the reads no longer load the whole change log, and the rules index the tree once. A project page went from about 520 ms to about 50 ms, and the first view from about 840 ms to about 250 ms. The summary on the Dashboard no longer builds the first view.
- A change shows where you are. Done, Undo, a date change, or a live change from the other partner no longer moves the page: the Undo is a toast at the bottom (Ctrl+Z or ⌘Z undoes while it shows), and an open page keeps its rows in place, with "Sort again" when the order changed.
- An open page refreshes in place after any change, once for a burst of changes, and in full after the connection comes back.
- In the new counts and Needs you reads, agent changes are those of the last 7 days.

## [1.20.0] - 2026-12-18

### Changed

- **Breaking for agents and the sync job.** The ext API moves to `/api/ext/v1/home/*`, `/notices/*`, and `/money/*`, with the scopes `home:read`, `home:write`, `home:export`, `notices:read`, `notices:reply`, `money:read`, and `money:write`. The MCP server is `couplefins-home`, and its tools drop "work" (`search_items`, `get_item`, `update_item`, `add_item`, `set_item_date`, `choose_option`, `add_blocker`, `set_party`, `set_place`, `add_item_place`, `end_item_place`, `list_phases`, `set_phase`, `move_item`, `apply_batch`). Every read tool is marked read-only. `docs/ext-api.md` lists each change under "Before and after v1.20.0".
- The export's `changes[].record_table` is `record_kind`, with the values `item`, `blocker`, `item_date`, `item_place`, `party`, `place`, `phase`, and `capture`.
- The menu has two tiers, Money and Home, with a switch at the top. Home's pages are at `/home`, and the daily notice says "On the Home page".
- The House page is Ownership, in Money, with Plan by area and House setup.
- Settings holds your account and tokens. Category groups are on Budget; accounts and settlement merchants are on Upload.
- One noun per concept in the tables and the code: items, item blockers, item dates, item places, phases, captures, and changes (migration 0032).
- Projects on the Home overview follow their phase, then their priority.

### Removed

- Written priority lists, their routes, and the export's `priority_lists` (migration 0031).
- The Map, Timeline, and Areas pages, and `/account`. Old `/work`, `/house`, and `/account` links land on the Dashboard.

## [1.19.3] - 2026-12-15

### Changed

- The project page shows each item as its title and one line. An opened task adds only what the line leaves out, and settled work is one line ("Dropped Dec 14") that opens to why it closed, Change, and its history.
- A record's history, on the project and decision pages, waits behind a tap and reads in plain words, one entry per write; agents' tokens are named once, at its foot.
- `GET /api/v1/work/records/{id}/history` returns those entries, each with its field changes, in place of a flat list of changes. The agent endpoints do not change.
- "Add a decision" and "Change the project" are in the project page's More menu, and a project with no cost lines has no Costs card.

### Fixed

- A row opened from a link keeps readable contrast.

## [1.19.2] - 2026-12-13

### Added

- The first view's `agent_line`: the count of agent changes in words, which the Work page shows.

### Changed

- A big agent run (ten or more writes on your items in one run: one token, no gap over ten minutes; a batch is always one run) is one line on the daily notice's New since, by the run's `why`, else "<token> made <n> changes"; smaller runs and people's changes keep a line per item.
- The count of agent changes on the notice and the Work page names the newest three big runs by their lines and counts the rest.

## [1.19.1] - 2026-12-12

### Added

- Tool replies link the pages of what they name: each item from `search_work` and `get_work_item` has its `url`, and each write answers `url` (the page of what changed) and `undo_url` (the review page).
- An agent's change to an item's dates, blockers, or places, or to a party, place, or phase, undoes in one step on the review page. A date comes back with its source; a blocker or place ends or comes back; a record's fields get back the values replaced.

### Changed

- The tracker is always open, and Work always shows in the navigation.
- Work behind a choice not made links to its decision's page.

### Removed

- The one-time tracker import (`POST /api/ext/v1/tracker/import`) and the cutover checks (`GET /api/ext/v1/tracker/checks`, the CLI's `tracker checks`).
- The `importer` token role and the `import:write` scope; a migration revokes every importer token and drops the import's keys.
- The `TRACKER__OPEN` setting, the 409 errors `TRACKER_CLOSED` and `TRACKER_OPEN`, and the health field `tracker_open`.

## [1.19.0] - 2026-12-12

### Added

- Phases: agents add phases in order, each with an optional start and end date, put projects in a phase with a priority, and order the steps under a project, through `list_work_phases`, `set_work_phase`, and `update_work_item`.
- Agents move items (a new parent or type, the ref kept) with `move_work_item`, and apply phases, moves, merges, and order changes all or nothing with `apply_work_batch`.
- Agents record a decision's choice with `choose_work_option`, for the person the token acts for; it lands final, and the decision's owner can undo it.
- Agents set a party's trade, license, reach-by, referred-by, and household person, and a place's plan area.
- The export lists the phases and each item's phase, priority, and position.

### Changed

- Every agent change applies at once, on any item, from either person's token, or is refused when it breaks a rule. Titles, owners, targets, areas, sharing, notes, drops, a decision's settings, moves, and merges no longer wait for a person. An agent's new item lands open, and a new project or decision with no owner is owned by the person the token acts for.
- A change written from a stale read applies, as a person's does, and keeps the value read.
- The owner of an item before an agent moved it or changed its owner can undo that change too.
- An untick, or Undo after Done, reopens an item that is still done and changes nothing otherwise. The tick reply no longer has `state`.

### Removed

- Held agent changes, settling, and Yes to all, with their routes and the review page's held sections. Changes still held when this version is deployed are marked withdrawn, kept in the log and not applied.
- The `proposed` argument of `add_work_item`.

## [1.18.0] - 2026-12-12

### Added

- Agents can add and change parties and places through the MCP endpoint with `set_work_party` and `set_work_place`: name, other names, kind, and what each is part of. A name another party or place already holds is refused with that record's id, so a check that runs twice adds one record.
- Agents can put an item at a place, or end it there, with `add_work_place` and `end_work_place`.
- An agent names a party or place by its id, its name, or one of its other names, ignoring case and outer spaces.
- A person's own Claude app can reach the MCP endpoint as a custom connector with an `agent-write` token. Each tool's description gives an agent with no other rules the conventions it needs: name items by title, say a change before making it, give the source as who, where, and when, put no amount in a title or field, and report each field's outcome.

## [1.17.11] - 2026-12-12

### Added

- Remember each device you log in on, with your password or Apple, for 90 days from the last login. On it you can still log in when someone else has used up the login attempts for your name, even from your own network.
- A remembered device has 20 password attempts of its own in each 15 minutes; past them it says "Too many attempts on this device".
- Settings `AUTH__LOGIN_ATTEMPTS_PER_NAME_EVERYWHERE` (default 50), `AUTH__LOGIN_ATTEMPTS_PER_KNOWN_DEVICE` (20), `AUTH__KNOWN_DEVICE_DAYS` (90, at most 3,650), and `AUTH__KNOWN_DEVICE_COOKIE_NAME` (`couplefins_device`). The defaults suit production, and no migration runs.

### Changed

- **Breaking:** Linking an Apple ID asks for your password. `/api/v1/auth/apple/link` is a POST with `current_password` and answers the Apple URL to open, where it was a GET that redirected; a wrong password answers 403.
- **Breaking:** Creating or rotating a service token on the Settings page asks for your password. `POST /api/v1/tokens` and `POST /api/v1/tokens/{id}/rotate` require `current_password`, and a wrong one answers 403; revoking still needs only your session.
- "Log Out Everywhere" says it also unlinks your Apple ID.

### Fixed

- A profile change or an Apple link made at the same moment as a password change, a partner reset, or "Log out everywhere" no longer brings back the old password and sessions.

### Security

- A name has 50 login attempts in each 15 minutes across all addresses on devices not remembered for it. Past that, the login says to log in on a device you have used before.
- Changing your password, your partner's reset, `reset-password`, and "Log out everywhere" also unlink your Apple ID and forget your other remembered devices. The device that changed the password stays remembered, and so does a remembered device that logged out everywhere. Service tokens keep working until revoked on the Settings page.
- An IPv4-mapped address counts as its IPv4 address for the login limits, and a value that is not an address shares one count.
- The password check for an Apple link or a service token counts against the login limits, as a password change does.

## [1.17.10] - 2026-12-12

### Added

- Work tracker. A Work page holds the household's projects, tasks, decisions with options, who owns and does each, what blocks what, and where it happens; either partner changes it and the change is final at once. Work stays out of the navigation until `TRACKER__OPEN=true`, which the cutover sets, and until then only the one-time import can write.
- The Work first view. "Needs you" lists the tasks that need you now: one you own or do whose date passed, or whose start, finish, or firm due is within 14 days (or its firm due within its lead time), and a wait you asked for that is due to be chased (past its expect-by, or 14 days after the ask); then proposals for you to answer. Home's Work count, the daily notice, and its phone list follow the same rule.
- The rest of the first view: "To decide" lists the decisions you can make now, each open project shows its status, its forecast, and a bar of tasks done once one is, and "Finished and agreed" opens the Done projects with when each was closed. Each item shows in one section only.
- A task whose firm due passed reads Late ("Firm due Dec 3 passed. Done, or what now?") even when it is on hold, blocked, or waiting. A wait reads "Waits on <party>, asked <date>" on every page and in the notice, and a decision says who decides it or who decided it ("Decided by Alice · Dec 9").
- Project and decision pages, and forms for items, parties, places, and priority lists. Recording a choice turns on that option's work and drops the other options' open work in one write. Mark a task done in one tap, with Undo. Work pages refresh when anyone changes the tracker.
- Phone captures. A thought captured from the daily notice waits in Work's Captured section to be filed onto an item or as a new one, or dismissed with a reason. Either of you files or dismisses either's captures; the other's sit behind one line ("2 of Bob's to file"), and a filing or dismissal for the other shows on both pages for 7 days with Undo for either of you. An agent files only the captures of the person it acts for, and its new item lands Proposed.
- Changes held for you. An agent's change to an owner, title, target, area, sharing, or a decision's settings, a drop, or a write on a value that moved since the agent read it waits on Work → Review for the person the agent acts for to apply or refuse. Agent writes on items you own are listed there with Undo, which reverses the whole write unless a value changed since.
- Work views: a dependency map (in words on a phone), a six-week timeline, a decision tree under each decision's options, and a places grid. A broken link is named in words as well as shown in red.
- Money from the plan model. The plan model pushes each area's budget, committed, forecast, and spent; the Areas view shows them with an "as of" date and a trend, and cost lines show on each option and item. A transaction carries at most one `area:<key>` tag.
- Daily notice. Each person gets one short notice a day: what the other person or an agent changed on their work, what needs them, counts of what waits on Work with the first three decisions named, and tokens near expiry, with a phone list of the tasks to tick. Ticks, unticks, and captures come back through the API.
- Service tokens. In Settings, either owner creates, rotates, and revokes tokens with one of four roles, `sync`, `agent-read`, `agent-write`, or `importer`. A token expires (90 days unless chosen, a year at most), warns 14 days before, and never works on `/api/v1`.
- Agent endpoint. `POST /mcp` serves eight tools: the three read tools to `agent-read` tokens and all eight to `agent-write`. A field an agent changes applies at once, is held for its person, or is refused; a call is a dry run unless it says otherwise, and each write records why, its source, and an optional self-declared label.
- Ext API under `/api/ext/v1`, in `docs/ext-api.md`: the tracker's version, export, open items, and checks; a read-only ledger (meta, transactions, settlements, balances) with each row's shares; the plan model's money push; and the one-time import. Money is a decimal string and errors are `{"error": {...}}`.
- `uv run python -m src.cli tracker checks --expect manifest.json` compares the import with the importer's manifest and exits non-zero on any difference, loop, or open work with no project or owner. The runbook is in `docs/deployment.md`.
- Ask chat reads the tracker, and changes an item's title, status, notes, target, or owner, or adds an item, after its confirmation card.
- Backups that fail loudly. A nightly job writes a custom-format dump, refuses one that is too small, from a pooled host, or from a database with no migrations, copies it off the machine, and prunes old dumps. `scripts/restore-test.sh` restores the newest dump into a scratch database, compares row counts, and boots the app against it.
- Insights names whose upload is missing for the month and holds the comparisons back until it arrives.

### Changed

- **Breaking:** Logout, change-password, reset-partner-password, unmarking a joint account, and deleting a settlement, a settlement link, a settlement merchant, or a House manual entry, loan, or obligation answer 204 with no body. Unlinking a row that is not linked answers 404, and acting on another person's profile or settlement answers 403, not 422.
- **Breaking:** A request that fails validation answers 422 with `{"error": {"code", "message"}}` on every route, not FastAPI's `{"detail": [...]}`.
- **Breaking:** A month with no payment has status `unpaid`, not `carried_forward`, in the dashboard, Settle Up, and chat.
- **Breaking:** Resetting your partner's password asks for your own password (`current_password`).
- **Breaking:** Responses drop fields nothing read, among them the dashboard's current-month and year-to-date summaries, the reconciliation's person summaries, category breakdowns, refund and net totals, and upload count, `account_id` on transactions, `copied_count` on a budget copy, and `score` on obligation candidates. Marking an account joint answers the account.
- Read today and day boundaries in the household's time zone, set with `HOUSEHOLD__TIME_ZONE` (default `UTC`), on the finance pages and the tracker alike.
- Round money the browser sends to the cent. The transaction editor holds Save until an amount has at most two decimals, and a settlement or budget under one cent is refused.
- A settlement linked to a transfer covers the month you drilled into and takes the transfer's date. The link card sits under the hero with its matches open, and a transfer's sent and received legs are one row.
- Dashboard and Settle Up word a month's state once: a month with no payment reads "unpaid", and one paid past zero reads "paid" with its date. The Dashboard drops tiles that repeated the hero's balance.
- The upload preview shows every new row behind "Show N more", lists every row the import would delete, and the result uses the preview's wording.
- Phone layouts for Transactions, House, Insights, Budget, Settle Up, and Month History keep the figures people came for instead of hiding or scrolling them. A group over budget shows its real percent.
- Dialogs open as bottom sheets on phones.
- Every page passes axe's serious and critical checks, contrast included; controls on Transactions, Budget's category groups, and Settle Up are 44px touch targets on phones, and a transaction row opens from the keyboard.

### Removed

- **Breaking:** `POST /api/v1/auth/set-initial-password`, its page, and `has_password` on the login people list. The couple's setup sets both passwords, and a lost one is reset by your partner or with `uv run python -m src.cli reset-password <name>`.
- **Breaking:** `GET /api/v1/reconciliation/period-status` and `PATCH /api/v1/transactions/splits`, which nothing called.

### Fixed

- Refresh pages when the other person changes data: every live update had reached the browser as a quoted string.
- Answer a settlement of zero or less with 422 instead of a server error.
- Keep the login form and its error after a wrong password, instead of returning to the name picker.
- Enter in a tag field adds the typed tag instead of submitting the form.
- Show a "Hand-entered" pill instead of an Unmark button that always failed on a hand-entered joint account, and send `/ask` home when chat is off.

### Security

- A password change ends every other session of that person, and the device that made it stays signed in; a partner's reset, `reset-password`, or "Log out everywhere" in Account ends all of them.
- Password checks are limited to 10 per name from one address and 30 per address in each 15 minutes, answered 429 past that. Set the limit with `AUTH__LOGIN_ATTEMPTS_PER_NAME`, `AUTH__LOGIN_ATTEMPTS_PER_ADDRESS`, and `AUTH__LOGIN_WINDOW_SECONDS`.
- Every response carries a Content-Security-Policy, `X-Content-Type-Options`, `X-Frame-Options`, and `Referrer-Policy` (and HSTS over HTTPS). Sign-in and setup requests over 16 KiB answer 413, and names over 50 characters or passwords over 1,024 answer 422.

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
