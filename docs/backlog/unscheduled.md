# Unscheduled Backlog

Ideas and features without version assignment. Move to a version file when ready to commit.

## Data & Import
- Automatic CSV format detection (support non-Monarch CSVs)

## Reconciliation
- Export reconciliation summary as PDF
- Email/notification when both uploads are in for a month

## Budgets
- Rollover unused budget to next month
- Budget alerts when approaching limit mid-month
- Pace line (daily cumulative spend vs ideal rate through current month) — Copilot Money's most praised pattern, but requires daily granularity within a month (different data shape from the year-overview sparklines in v0.7.x). Could be a dashboard sparkline or an Insights page detail view.

## Together Session & Communication
- Monthly recap card at finalization — fun stats: top merchant, biggest category swing, biggest single transaction, streak of months under budget
- Milestones / streaks — "6 months tracking", "3 months under budget on Food & Dining", "$X,XXX settled total"

## Recurring & Smart Detection
- Recurring expense detection — same merchant + similar amount across months → surface as a "Subscriptions" view
- ~~Natural language spending queries via Claude API~~ → moved to v1.5.x (Chat Assistant)

## Chat Assistant
- Memory tool / cross-session persistence — needs storage + person-scoping design. Security note for that design: persistent memory is a prompt-injection reinfection vector (Anthropic containment write-up, May 2026) — plan startup-phase scanning of persisted state.

## UI & UX
- Keyboard shortcuts for common actions
- PWA manifest + service worker — installable on mobile, push notification for "time to export your CSV" on the 1st

## Infrastructure
- Rethink cold start — what should a fresh database actually get? v1.14.0 made
  a fresh database bootable by committing a generic default taxonomy, with the
  household's own as a gitignored override. That fixed the blocker but left the
  shape unexamined: seeding still happens at every boot behind a row count, the
  two fixtures can drift, and a new household gets 77 categories it never chose
  rather than being asked. Worth considering: seed on first setup instead of at
  boot, let the first CSV upload propose the taxonomy, or make the default
  editable in Settings before any data lands.

## External read interface

Epic. The maintainer (2026-10-03): couplefins is the source of truth for the couple's finances, and other
tools read it through one generic interface. Monarch CSVs are how data arrives for now, not the
model: a bank's own statement, a direct bank feed, or another aggregator can replace them. The
first consumer is a private sync tool that fills a joint account's log in a spreadsheet from
couplefins. Nothing here is specific to that consumer: the account is one joint account, and a
budget line is one tag namespace.

**Shape options**

| Option | For | Against |
|---|---|---|
| HTTP JSON under `/api/ext/v1` on the deployed app | Already hosted at couplefins.fly.dev with one instance and one database; a consumer needs a URL and a token, nothing else; works the same from the maintainer's Mac and from a hub; FastAPI generates the OpenAPI schema per version; routes stay 5-10 lines over existing use cases | Needs non-browser auth (story below); each call wakes Neon |
| CLI with JSON stdout (`python -m src.interface.cli`) | Matches how a sync tool shells out to other CLIs | Every consumer machine needs a checkout, Python 3.14, and `DATABASE__URL`, which brings back the version drift the v1.1.1 schema guard exists for |
| Python package import | No transport | Couples consumers to `src/` internals and async SQLAlchemy; consumer holds database credentials |
| The MCP server (v1.9.3) | Already exists and exposes reads and writes | Shaped for agents: chat-shaped results, two-phase confirmation, no versioned contract. It stays the surface for Claude sessions |

**Recommendation: HTTP.** It is the only option where the consumer holds no database
credentials and no copy of the code, and the only one that already runs where a future hub
could reach it.

**Shared rules for every story here**

- New router `src/interface/api/routes/ext.py` with its own schemas in
  `src/interface/api/schemas/ext/`, mounted at `/api/ext/v1`. It never shares response models with
  `/api/v1`, which is the web UI's private contract and changes with every Orval regeneration.
- Read-only first. No ext route mutates. Writes (tagging a transaction from a consumer) come
  later, as a separate story with a `write` scope, reusing `BulkModifyTagsUseCase`.
- Versioning: within v1 only additive changes (new endpoints, new optional fields, new optional
  query params). A removed field, renamed field, or changed meaning is `/api/ext/v2`, and v1 stays
  served until its consumers move. `GET /api/ext/v1/meta` returns `api_version` (`"1.<minor>"`),
  bumped on each additive change and noted in `CHANGELOG.md`.
- Money is a decimal string (`"-5299.00"`), signed per the existing convention (negative = out).
  Dates are ISO `YYYY-MM-DD`.

Importers behind one interface and Namespaced tags for consumer labels moved to
[v1.15.x](v1.15.x.md), which needs them first.
The service-token story (now v1.17.1, Service tokens) and Read API v1 (v1.17.6) moved to
[v1.17.x](v1.17.x.md), whose work tracker needs them first.

## Work tracker: after the cutover

Epic. What the first cut of the work tracker ([v1.17.x](v1.17.x.md)) leaves out, in the order to
build it. Each story follows that series' shared rules and model.

- [ ] **Repeating tasks**
    - Effort: S
    - What: A task may repeat at an interval; marking it Done creates the next one, linked to the
      last.
    - Why: Upkeep that comes back stays on the list without anyone entering it again.
    - Dependencies: Cutover run (v1.17.10)
    - Status: Not Started
    - Notes:
        - `work_items` gains `repeat_interval`. The next task's dates count from the Done date, and
          each occurrence keeps its own history.
        - Acceptance: Done on a repeating task creates the next with the same owner, doer, and
          places, linked to the last; dropping one ends the series.

- [ ] **Windows and doors as places**
    - Effort: S
    - What: Windows and doors become places, each part of the room it sits in, so items name them
      as they name rooms.
    - Why: Work on one window or door is found by its place, not by searching text.
    - Dependencies: Cutover run (v1.17.10)
    - Status: Not Started
    - Notes:
        - `places` gains a `kind` (room, opening, other) and an optional `model_ref`, entered by
          hand, for the mark in a drawing.
        - Acceptance: an item at a window shows under its room in the places grid; a window's
          area is its room's.

- [ ] **Share principal for outside viewers**
    - Effort: M
    - What: A share principal, valid only on `/api/share/v1`, lets someone outside the household
      read, and later comment on, the items shared with them, and never serves money or
      owners-only items.
    - Why: Rule 10. The people who do the work need its schedule, and the app assumes exactly two
      people in login, partner reset, and the finance math, so an outside login must never reach
      a finance route.
    - Dependencies: Cutover run (v1.17.10)
    - Status: Not Started
    - Notes:
        - Until this ships, viewers get a one-way file made outside this repo from the local copy:
          each job's doer, dates, and order six weeks out, with no money and no owners-only items.
        - `shared_with` on an item defaults by type.
        - Acceptance: a test over the app's route table shows every route outside `/api/share/v1`
          refuses the principal; no shared read has a money field or an owners-only item.

- [ ] **Findings**
    - Effort: M
    - What: A finding records something found (the text as found, its source, its date, and its
      places) and stays flagged until items address it or a person closes it with a reason.
    - Why: Rule 11: what an inspection turns up is kept until work is planned for it or it is
      ruled out.
    - Dependencies: Cutover run (v1.17.10)
    - Status: Not Started
    - Notes:
        - Tables `findings (id, text, source, found_on, closed_reason, closed_change_id)`,
          `finding_places`, `finding_items`. Agents record and link findings in the at-once tier;
          a person closes one. The open flag is computed in `src/domain/work_status.py`.
        - Acceptance: an open finding with no addressing item is on the exceptions list; closing
          needs a reason; no finding is deleted.

- [ ] **Payments by area**
    - Effort: S
    - What: Joint payments carry an `area:` tag, the outside plan model reads them through Read API
      v1 and sends spent per area and paid per cost line in its snapshots, and the area view and
      cost lines show them.
    - Why: Spent comes from couplefins' own rows, and the plan model uses paid in each line's
      forecast; the app shows only what the plan model sends, so each figure has one home.
    - Dependencies: Read API v1 (v1.17.6); Area tags on payments (v1.17.7); Snapshot tables and the
      push route (v1.17.7); Cutover run (v1.17.10)
    - Status: Not Started
    - Notes:
        - The snapshot columns `spent` and `paid` exist from v1.17.7; this story fills and shows
          them. The plan model reads with `tag_prefix=area:`; this story adds `finance:read` to the
          `money-push` role's allowed list, and the plan model rotates its token to gain it.
        - The area view lists joint payments with no `area:` tag, for tagging; an excluded row
          counts nowhere, as in `src/domain/pots.py`.
        - Acceptance: an area's spent equals the sum of its tagged rows that the Read API returns;
          a row with no area tag counts in no area and shows on the untagged list; the area view
          still shows no capital-account figure.
        - Outside this repo: depends on work in the private money model.

- [ ] **Undo a reopening exactly when a chosen option was erased**
    - Effort: S
    - What: Undo of an agent's `reopen_decision` writes nothing when any option chosen before the
      reopening was erased since, and is not refused because of an item erased elsewhere.
    - Why: On a pick-any decision with two chosen options, one erased by `delete_item` after the
      reopening, Undo makes the decision final with only the other. A decision settled only in
      words can't be told from one whose only option was erased, so any `delete_item` since
      refuses its Undo; the owner records the choice again.
    - Dependencies: `reopen_decision` (v1.21.1)
    - Status: Not Started
    - Notes:
        - `erase` removes an item's changes, so `_choice_moved` in
          `src/application/use_cases/home/undo.py` can't tell which decision an erased option was
          under. The `deleted` change could name the parent it had.

- [ ] **OAuth sign-in for a person's own Claude**
    - Effort: L
    - What: A person connects their own Claude (a custom connector, or Claude Code in a session)
      to the MCP endpoint by signing in to couplefins with OAuth, and both owners see and revoke
      each connection on the Settings page.
    - Why: A shared key cannot tell who is acting, so a client that acts as one person needs that
      person's own sign-in (Claude's connector documentation); the MCP specification says an HTTP
      server SHOULD follow its OAuth flow.
    - Dependencies: Cutover run (v1.17.10); Service tokens and scope checks (v1.17.1); Remote MCP
      endpoint with static bearer tokens (v1.17.3)
    - Status: Not Started
    - Notes:
        - The specification and the clients disagree: Claude, Claude Code, and Linear accept
          static keys, Atlassian keeps API tokens for machine use and OAuth for people, and the
          specification prefers OAuth. Unattended agents keep static tokens on the MCP endpoint
          (v1.17.3), and the sync job keeps its token on the ext API; a person at a client uses
          this.
        - Follow the MCP authorization specification, revision 2026-07-28:
            - The endpoint publishes OAuth protected resource metadata (RFC 9728) naming its
              authorization server and `scopes_supported`, and its 401 links to it.
            - It accepts only access tokens issued for its own URL as audience (RFC 8707
              `resource`), and passes none through.
            - Access tokens are short-lived; a public client's refresh token rotates on each use.
            - The consent screen shows the client's name, its redirect host, and the scopes asked
              for, with a read-only choice (as Linear's consent screen offers).
            - Clients register with a client ID metadata document; dynamic client registration is
              deprecated in this revision.
        - Claude's documentation names the 2025-03-26 to 2025-11-25 authorization revisions, not
          2026-07-28, and Claude's connector form still offers dynamic registration; check Claude's
          client against this server before building, and record what differs.
        - couplefins acts as its own authorization server: the consent screen uses the existing
          session, from a password or Sign in with Apple. Authorization codes use PKCE, as the
          OAuth 2.1 draft requires.
        - Each connection is recorded as the person, channel `mcp`, with the client's name. Tokens
          use the v1.17.1 format with their own types (access and refresh), stored as hashes.
        - The Settings page gains Connected apps beside Tokens: each connection's person, client,
          redirect host, scopes, created, and last used, and Revoke, which ends its refresh and
          access tokens at once. Removing a server in Claude Code does not revoke its tokens, so
          the list is where a connection ends.
        - Built earlier so this fits: v1.17.1's `resource:action` scopes and single principal
          resolver; v1.17.3's fixed endpoint URL, its `WWW-Authenticate` 401, and scope-filtered
          tool lists.
        - Acceptance:
            - A client with no token gets 401 with the metadata link, and the metadata names the
              authorization server and scopes.
            - A token issued for another audience gets 401.
            - A person connects their own Claude, sees the redirect host and scopes at consent,
              and their writes are recorded as them with channel `mcp`.
            - Revoking the connection on Settings makes its next call get 401.
            - A read-only connection lists only read tools.
