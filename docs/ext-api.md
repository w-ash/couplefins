# The ext API: the contract for jobs and agents

Routes under `/api/ext/v1` take a service token only (`Authorization: Bearer cfns_...`);
a session cookie never authenticates here, and a token never authenticates `/api/v1`.
Each route declares the scope it needs; a route that declares none refuses every token.
Within v1 changes are additive. Money is a decimal string. Dates are `YYYY-MM-DD`, times
ISO 8601 with an offset. Errors are `{"error": {"code", "message"}}`: 401 for a missing,
unknown, expired, revoked, or rotated-away token; 403 for a token without the route's
scope; 409 `TRACKER_CLOSED` for a tracker write before the cutover, and
`TRACKER_OPEN` for an import after it; 422 for a refused
request or row, with `code` `VALIDATION_ERROR`, `LOOP`, or `CONSTRAINT` and a plain
message. A body or parameter that fails its schema is `VALIDATION_ERROR` too, and its
message names each failing field by path (`items.0.title: Field required`). The
browser API answers a failed schema the same way.

Clients call the canonical host, `https://couplefins.com`; any other host answers 308,
and a client may drop the header when it follows a redirect to another host.

A token within 14 days of expiry gets `Couplefins-Token-Expires: YYYY-MM-DD` on each
response; the header is absent otherwise. The OpenAPI document (`/api/openapi.json`) is
the final word on each shape.

## Roles and scopes

A token has one role, fixed when it is made, and holds exactly that role's scopes: no
scope is chosen or added per token. Scopes follow the role and are not stored with the
token, so a change to a role's scopes reaches every live token of the role at once, with
no rotation. The roles, by who holds the token:

| Role | Held by | Scopes |
|---|---|---|
| `sync` | The sync job on the Mac: one token for all its calls | `tracker:read`, `tracker:export`, `notices:read`, `notices:reply`, `finance:read`, `snapshots:write` |
| `agent-read` | An agent that only reads, through the MCP endpoint | `tracker:read` |
| `agent-write` | An agent that writes, through the MCP endpoint, by tier | `tracker:read`, `tracker:write` |
| `importer` | The private importer, short-lived, for rehearsals and the cutover | `import:write`, `tracker:read`, `tracker:export` |

An `agent-read` or `agent-write` token acts for one person (`for_person_id`), who settles
its held changes. Agents that share one token tell their changes apart by a
self-declared `agent_label` (The remote MCP endpoint, below). Any other role name,
`reader`, `money-push`, and `agent:<name>` among them, is refused when a token is made.

## Any live token

### `GET /api/ext/v1/token` (scope: any live token)

```json
{"name": "frigg-sync", "role": "sync",
 "scopes": ["tracker:read", "tracker:export", "notices:read", "notices:reply",
            "finance:read", "snapshots:write"],
 "expires_at": "2027-03-10T07:42:34Z"}
```

## Import and cutover checks (v1.17.2)

### `POST /api/ext/v1/tracker/import` (scope `import:write`)

One batch, applied whole or not at all. Every record carries a `key` the importer keeps
stable (an old row ID). Records name each other by key, never by app id, and a key from
an earlier batch resolves. A record whose key the app already holds counts as unchanged
and adds nothing, so a batch sent twice adds nothing the second time.

```json
{
  "parties": [{"key": "CT-1", "name": "A roofer", "kind": "firm",
               "other_names": [], "member_of": null, "reach_by": null, "referred_by": null,
               "trade": null, "license": null, "person_id": null}],
  "places":  [{"key": "room:kitchen", "name": "Kitchen", "other_names": [],
               "part_of": null, "area_key": null}],
  "items": [{"key": "DC-12", "type": "decision", "title": "...", "status": "On hold",
             "parent": "job:roof", "former_ids": ["DC-12", "DC-15"],
             "owner_person_id": "<uuid>", "doer": "CT-1", "waiting_on": null,
             "asked_on": null, "expect_by": null, "target": null, "firm_due": null,
             "firm_due_set_by": null, "miss_cost": null, "lead_time_days": null,
             "area_key": null, "shared_with": null, "notes": "", "pick": "one",
             "decided_by": null, "outcome": null, "fallback": null, "replaces": null,
             "merged_into": null, "places": ["room:kitchen"],
             "dates": [{"kind": "start", "value": "2027-01-05", "source": "...",
                        "confirmed_on": null}]}],
  "links":   [{"item": "AC-104", "blocker": "DC-12", "key": null}],
  "changes": [{"item": "DC-12", "at": "2026-11-01", "field": "outcome",
               "old_value": null, "new_value": "...", "why": "...", "source": "...",
               "key": null}]
}
```

- Every list is optional. Only `key`, and for items `type`, `title`, `status`, are
  required; other fields default as shown.
- `type`: `project`, `task`, `decision`, `option`. `status`: `proposed`, `open`,
  `on_hold`, `done`, `dropped`, `decided`, `final`, `merged`, written either way ("On
  hold" or `on_hold`). Party `kind`: `person`, `firm`, `agency`, `group`, `agent`,
  `other`. Date `kind`: `start`, `finish`, `booked`, `started`.
- A decision's `pick` defaults to `one`. Owners go on projects and decisions only.
- `decided_by` is who may settle a decision: null (either person alone), `both`, or a
  person's id; anything else, or a decider on anything but a decision, is refused, here
  and on every other write. `not_recorded` marks a decided or final decision whose decider the old
  record does not name; only the import sets it, and the app treats the decision as
  settled. The Work pages and the agent tools refuse it.
- A link's key defaults to `<item>><blocker>`; a change's to a digest of its content.
  A change's `at` is a date (midnight UTC) or a time (no offset is UTC); it is kept in
  the log in UTC.
  Every imported change is recorded as the import's.
- Refused, as a single write refuses them: a new item's former ID already in use or one
  that reads as a ref (`W-1`, `12`), two records with one key, a key that names nothing,
  an option not under a decision, open work under a merged item, an item merged into
  itself, a party or place inside itself, two dates of one kind on an item, a change
  whose `why` is blank, a decided decision with no chosen option or outcome,
  `decided_by` `not_recorded` on anything but a decided or final decision, and a batch
  that would close a loop.

Reply:

```json
{"added":     {"items": 4, "links": 1, "parties": 1, "places": 1, "changes": 1},
 "unchanged": {"items": 0, "links": 0, "parties": 0, "places": 0, "changes": 0},
 "refs": {"DC-12": "W-3", "AC-104": "W-2"}}
```

`refs` names every item in the batch, new or not.

The import sends a fixed number of statements, about 22, whatever the batch size: one
read per kind of lookup, one for all the new refs, and one insert per table. A batch of
300 items, 94 parties, 20 places, and 228 links took 0.2 s against a local database
(`tests/integration/work/test_import_size.py`). Before this, a batch the rehearsal's size
(293 items) sent 3,543 statements and took 73.9 s against a remote database, about 21 ms
a statement. At that round trip the import is estimated at under 1 s (22 statements,
about 0.5 s, plus the local work). The cutover rehearsal measures the real time. A
client sets its timeout well above that time, and before any retry reads
`GET /api/ext/v1/tracker/checks` to see whether the batch landed.

### `GET /api/ext/v1/tracker/checks` (scope `tracker:read`)

```json
{"passed": true,
 "counts": {"task": {"open": 61, "on_hold": 3}, "decision": {"open": 17}},
 "links": [{"item": "W-2", "blocker": "W-3"}],
 "loops": [],
 "unplaced": [],
 "unowned": [],
 "former_ids": {"AC-104": "W-2", "DC-12": "W-3", "DC-15": "W-3"}}
```

`unplaced`: open tasks and decisions not under a project. `unowned`: those with no owner
up their chain (Proposed aside). `passed` is true when `loops`, `unplaced`, and `unowned`
are empty.

## Where this differs from the sync client's assumed shapes

- Import: as assumed, with these additions: `key` on links and changes is optional (the
  app derives one); a key from an earlier batch resolves; party kinds also include
  `agency`, `group`, and `agent`.
- Checks: as assumed, plus `passed`.

## The remote MCP endpoint for agents (v1.17.3)

`POST https://couplefins.com/mcp`, Streamable HTTP, stateless (no session id). It serves
the 2026-07-28 revision (each request carries `MCP-Protocol-Version`, `Mcp-Method`, for a
tool call `Mcp-Name`, and the `_meta` envelope) and the 2025 handshake revisions
(`initialize` first). Only an `agent-read` or `agent-write` token is accepted; any
other token, a cookie, or no token gets 401 with `WWW-Authenticate: Bearer realm="couplefins",
error="invalid_token"`. The sync job does not use it.

| Tool | Scope | Does |
|---|---|---|
| `search_work` | `tracker:read` | Items with their computed state; filter by text, type, state, open only |
| `get_work_item` | `tracker:read` | One item in full, with dates, blockers, places, children, history |
| `list_captures` | `tracker:read` | The open captures of the person the token acts for: `{captures: [{id, text, captured_at}]}` |
| `update_work_item` | `tracker:write` | `{item, changes, expect, why, source, agent_label, dry_run}`; each field applied, held, or refused by tier |
| `add_work_item` | `tracker:write` | `{type, title, parent, fields, proposed, why, source, agent_label, dry_run}`; a task applies, or lands Proposed with `proposed` or a held field in `fields`; a project, decision, or option lands Proposed |
| `set_work_date` | `tracker:write` | `{item, kind, value, expect, why, source, agent_label, dry_run}`; a stale date is held |
| `add_work_blocker` | `tracker:write` | `{item, blocker, why, source, agent_label, dry_run}` |
| `file_capture` | `tracker:write` | `{capture, item, type, title, parent, why, agent_label, dry_run}`; files one capture onto an item or as a new item, which lands Proposed |

A token sees only the tools its scopes allow: `agent-read` the three read tools,
`agent-write` all eight. A write tool called with an `agent-read` token answers a scope
error and writes nothing. Each tool's listed input schema is the one its arguments are
checked against before anything runs: a missing, unknown, or mistyped argument (a field
of `changes` or `fields` included) is refused. A refusal is a result with `isError:
true` and the ext routes' error body, `{"error": {"code", "message"}}`: the codes and
the per-field message (`changes.lead_time_days: Input should be a valid integer`) are
the ext routes' (`VALIDATION_ERROR`, `LOOP`, `NOT_FOUND`, `FORBIDDEN`, ...). `dry_run` defaults to true: a dry run is the call itself,
rolled back, so it runs every check the call runs (a field given twice, a missing
parent, a loop, a bad label) and keeps nothing; a ref it draws for a new item stays
used. Every write
needs `why` and `source`; `item` is a ref (`W-12`) or a former ID. `add_work_item`
refuses a field given both beside `fields` and in it (`title` beside `fields.title`).
`proposed` (default false) is for a task whose source does not state it plainly: the
task lands Proposed, out of open counts and the first view until an owner sets it open,
like an agent's project, decision, or option. A task a source states plainly leaves it
out and applies at once. A field has one tier whichever tool sets it: a field in
`fields` that `update_work_item` would hold (an owner, title, target, area, sharing, or
a decision's settings) lands the whole new item Proposed, so it waits for its owner's
yes with everything the agent gave it; `notes` refuses the call.

`agent_label` is optional: a short name the agent gives itself, 1 to 40 letters, digits,
spaces, dots, dashes, or underscores, starting with a letter or digit (trimmed; empty
counts as none). Any other value refuses the call, which writes nothing. Each change the
call records keeps it beside the token's name and role, and the history, the review of
agent changes, and the export show it. It is self-declared: the app does not check it,
so it tells apart agents that share one token and proves nothing about who wrote. The
token's name is the only identity the app vouches for. `update_work_item`
answers `{"ref", "dry_run", "fields": [{"field", "outcome", "old", "new", "reason"}]}`,
where `outcome` is `applied`, `held`, `refused`, `would apply`, or `would hold`.

`file_capture` files one open capture of the person the token acts for, in one write:
onto an existing item (`item`, a ref or former ID), or as a new item (`type`, `title`,
and `parent` but for a project); give one or the other. A new item lands Proposed. It
takes no `source`: the capture is the source of every change it records, as "Captured
on the daily notice, YYYY-MM-DD". It records the capture's words on the item (field
`capture`, with the capture's id as `value_read`) and the item on the capture (field
`filed_as`), and the capture leaves
`list_captures` and the person's first view. It answers `{"dry_run", "capture", "ref",
"new", "status"}`; on a dry run for a new item `ref` is null and `status` is the one it
would land at. Filing onto an item changes none of its fields, so it applies at once;
nothing is held. A capture already filed or dismissed, or another person's, is
refused. Only a person dismisses a capture, on the Work page.

Tiers: at once, a `status` move on open work (`open` and `on_hold` to each other, and
either to `done`, but a decision or option is never done), `doer_party_id`,
`waiting_on_party_id`, `asked_on`, `expect_by`, `firm_due` with its setter and
`miss_cost`, `lead_time_days`, dates, blockers. Held for the person the token acts for:
`owner_person_id`, `title`, `target`, `area_key`, `shared_with`, `status` `dropped` from
open or on hold, `pick`, `decided_by`, `outcome`, `fallback_option_id`, `replaces_id`,
and any field whose `expect` no longer matches. Refused: `notes`; any other `status`
move: a yes or no to a Proposed item (its owner's answer), reopening done or dropped
work, a move to or from `decided`, `final`, or `merged` (an agent never chooses; a
person reopens a decision with Reopen), and `done` on a decision or option; and
`decided_by` `not_recorded` (only the import sets it; the whole call is refused and
writes nothing). The moves are one table for people and agents
(`src/domain/work_tiers.py`): a person moves among Proposed, open, on hold, done, and
dropped, and a new item starts Proposed, open, or on hold.

## The read-only copy (v1.17.4)

### `GET /api/ext/v1/tracker/version` (scope `tracker:read`)

`{"version": "<id of the newest change>"}`, or `null` before the first change. Answered
from the app's memory: no database query once loaded at boot. Compare as text; fetch the
export only when it differs.

### `GET /api/ext/v1/tracker/export` (scope `tracker:export`)

The export holds both people's captures and every held change, so only the `sync` and
`importer` roles, which act for no one person, hold its scope. An agent reads items
through the MCP tools and `open-items`.

```json
{"version": "...", "exported_at": "...",
 "items": [...], "parties": [...], "places": [...], "priority_lists": [...],
 "captures": [], "changes": [...]}
```

Items are sorted by ref, the rest by id. Every key is always present, `null` when unset.
An item record, in this key order:

`ref` (`W-n`), `former_ids`, `title`, `type`, `status` (stored form: `on_hold`, not "On
hold"), `state` (computed: `inactive`, `blocked`, `waiting`, `ready`, `underway`, `late`,
or for projects `not_started`, `underway`, and for any item its status when that decides),
`flags`, `owner` (`{person_id, name}`, inherited from the item's project or decision),
`parent` (`{ref, name}`), `blocked_by` (`[{ref, name}]`), `places` (`[{id, name}]`),
`doer` and `waiting_on` (`{id, name, person_ids}`), `asked_on`, `expect_by`, `target`,
`firm_due`, `firm_due_set_by` (`{id, name, person_ids}`), `miss_cost`, `lead_time_days`,
`start`, `finish`, `booked`, `started` (each `{value, source, confirmed_on}`),
`starts_after`, `forecast`, `health`, `undated`, `decide_by`, `area` (inherited),
`area_key` (its own), `shared_with`, `pick`, `decided_by`, `outcome`, `merged_into`
(`{ref, name}`), `notes`, `created_at`.

`person_ids` names the household people a party stands for: a party with a `person_id`
names that person; a group names its members that are people (Alice and Bob for a group
of both); a firm names none.

A party: `id`, `name`, `kind`, `other_names`, `member_of`, `reach_by`, `referred_by`
(each `{id, name}`), `trade`, `license`, `person_ids`. A place: `id`, `name`,
`other_names`, `part_of` (`{id, name}`), `area_key`. A priority list: `id`, `writer`
(`{person_id, name}`), `written_at`, `steps` (`[{position, text, items: [{ref, name}]}]`).
A change: `id`, `at`, `actor_kind`, `person_id`, `for_person_id`, `token_name`, `role`,
`agent_label` (the label an agent sent with the write, self-declared and not proof of
who wrote; null otherwise), `channel`, `record_table`, `record_id`, `field`,
`value_read`, `old_value`, `new_value`, `why`, `source`, `state`, `reverses_change_id`,
`ref` (when the record is an item). `actor_kind`, `channel`, and `state` are closed
sets, listed in the OpenAPI document.

The tracker has no money field and no item whose job is to hold a number. Free text (a
decision's outcome, a miss cost, notes, a change's old and new values) is kept as
written and may quote an amount: that is history, never a source for a figure.

Differences from the sync client's assumed shapes:

- `status` comes in the stored form (`on_hold`, `open`, ...), as every other route sends
  it, not capitalized words. The import accepts either.
- A party reference is `{id, name, person_ids}`: parties have ids, not refs.
- Extra keys beyond the assumed ones: `flags`, `blocked_by`, `places`, `firm_due_set_by`,
  `miss_cost`, `lead_time_days`, `starts_after`, `forecast`, `health`, `undated`,
  `decide_by`, `area`, `area_key`, `pick`, `decided_by`, `outcome`, `merged_into`, `notes`,
  `created_at`.

## Read API v1 (v1.17.6)

Read-only finance routes, each with scope `finance:read`, which only a `sync` token
holds. An agent or importer token gets 403 here, and every token gets 401 on
`/api/v1`. Each list is wrapped in an object; there is no pagination.
Money is a decimal string with two places (`"-80.00"`). Ids are UUIDs.

### `GET /api/ext/v1/meta` (scope `finance:read`)

```json
{"api_version": "1", "app_version": "1.15.6",
 "persons": [{"id": "<uuid>", "name": "Alice"}, {"id": "<uuid>", "name": "Bob"}],
 "accounts": [{"id": "<uuid>", "name": "Chase", "kind": "personal",
               "owner_person_id": "<uuid>", "hand_entered": false},
              {"id": "<uuid>", "name": "Joint Checking", "kind": "joint",
               "owner_person_id": null, "hand_entered": false}]}
```

`kind` is `personal` (one owner) or `joint` (`owner_person_id` null). `hand_entered`
is true for a joint account whose rows were all entered by hand on the House page
(closing costs paid through escrow, for example). Accounts are sorted by name.

### `GET /api/ext/v1/transactions?from=YYYY-MM-DD&to=YYYY-MM-DD[&account_id=][&tag=][&tag_prefix=]` (scope `finance:read`)

Every row dated from `from` to `to`, both included: transfers, income, excluded rows,
and settlement legs too, each flagged. `account_id` keeps one account's rows; `tag`
(may repeat) keeps rows carrying every named tag; `tag_prefix` (a namespace with its
colon, such as `trip:`) keeps rows carrying a tag in it. Rows are sorted by date, then
id.

```json
{"transactions": [
  {"id": "<uuid>", "account_id": "<uuid>", "date": "2026-01-18", "amount": "-12.35",
   "merchant": "Coffee Shop", "category": "Coffee Shops",
   "category_group": "Food & Dining", "group_kind": "expense",
   "original_statement": "COFFEE SHOP", "notes": "", "tags": ["shared", "s70"],
   "payer_person_id": "<alice>", "payer_percentage": 70,
   "shares": [{"person_id": "<alice>", "percentage": 70, "amount": "-8.65"},
              {"person_id": "<bob>", "percentage": 30, "amount": "-3.70"}],
   "depositor_person_id": null, "household": true, "is_settlement": false,
   "is_excluded": false, "month_finalized": false, "import_id": "<uuid>"}]}
```

- `amount` is signed as imported: money out is negative.
- `category_group` and `group_kind` (`expense`, `transfer`, `income`) are null for a
  category not yet mapped. Only `expense` rows are spending; Settle Up and the budgets
  leave out `transfer` and `income` rows, and rows with `is_settlement` or
  `is_excluded`.
- `payer_person_id` is null on a joint account's row. `depositor_person_id` is set only
  on a joint row (whose deposit it is).
- `shares` is the row's split on every row, whatever its group kind, one entry per
  person in `meta`'s order: a personal row splits between its payer
  (`payer_percentage`) and the partner; a joint deposit with a depositor is the
  depositor's alone; any other joint row splits by its owner shares, 50/50 by default.
  Percentages sum to 100. Each amount has the row's sign and the amounts sum to
  `amount` exactly (the payer's share, on a joint row the first person's, rounds
  half-up, and the other takes the rest). The Transactions page shows the same split, unsigned, and hides it on
  transfer and income rows other than a joint deposit. `shares` is empty only for a row
  whose payer or owners are not the couple (stale data).
- `month_finalized` is true when the row's month is finalized.
- `import_id` is the upload that last wrote the row.
- `id` is the row's id. It survives a re-import while the row's natural key (date,
  amount, account, original statement, occurrence) matches; importing the same file
  again adds nothing and changes no id. A row a re-import removes, and a later import
  brings back, gets a new id. Key on `id`, and treat an id that is no longer returned
  for its dates as removed.
- 422 when `from` is after `to`, when the range is longer than 366 days counting both
  ends (a full leap year is allowed), when `from` or `to` is missing, or when
  `tag_prefix` is not a namespace.

### `GET /api/ext/v1/settlements?year=YYYY` (scope `finance:read`)

The settlements with a portion in `year`, as Settle Up lists them for that year,
oldest first.

```json
{"settlements": [
  {"id": "<uuid>", "amount": "73.70", "from_person_id": "<bob>",
   "to_person_id": "<alice>", "method": "Venmo", "is_waived": false, "notes": "",
   "settled_at": "2026-02-12T18:04:00Z", "created_at": "2026-02-12T18:04:00Z",
   "linked_transaction_ids": ["<uuid>"],
   "portions": [{"year": 2026, "month": 1, "amount": "43.70"},
                {"year": 2026, "month": 2, "amount": "30.00"}]}]}
```

`portions` are the months the payment covers, fixed when it was recorded and summing
to `amount`; a portion may be negative when it hands back a month owed the other way.
A payment covering months in two years appears under both years. `method` is null on a
waiver. `linked_transaction_ids` are the transfer rows that carried the payment.

### `GET /api/ext/v1/balances?year=YYYY` (scope `finance:read`)

The year's balances as Settle Up shows them, direction-resolved. Each figure is
`{"amount", "from_person_id", "to_person_id"}`, meaning the first owes the second a
positive amount, or null for zero.

```json
{"year": 2026,
 "months": [{"month": 1,
             "charged": {"amount": "43.70", "from_person_id": "<bob>",
                         "to_person_id": "<alice>"},
             "paid": null,
             "balance": {"amount": "43.70", "from_person_id": "<bob>",
                         "to_person_id": "<alice>"},
             "status": "unpaid"}],
 "total": {"charged": {...}, "paid": null, "balance": {...}}}
```

- `months` holds the year's months with charges or portions, in order.
- `charged` is the net of the month's shares owed between the two; `paid` the net of
  the settlement portions applied to it; `balance` is `charged` less `paid`.
- `status`: `settled` (balance zero), `partially_settled` (some portions, balance
  left), or `unpaid` (no portion yet).
- `total` is the year: each figure the sum of its months.
- A year with no activity answers `"months": []` and a `total` of nulls.

`year` is 1 to 9999; anything else gets 422.

### The contract test

`tests/contract/ext_v1_openapi.json` is the `/api/ext/v1` subset of the OpenAPI
document. `tests/contract/test_ext_v1_contract.py` fails when the app removes a path,
method, parameter, response, or field from it, makes a field optional, changes a type
(nullability included), or adds a required parameter; added paths, fields, and optional
parameters pass. After an additive change, refresh the snapshot with
`uv run python -m tests.contract.ext_contract`.

## The plan model's push (v1.17.7)

### `PUT /api/ext/v1/money/snapshots` (scope `snapshots:write`, role `sync`)

```json
{"as_of": "2026-12-01",
 "areas": [{"area_key": "yard", "name": "Yard", "budget": "10000.00", "committed": "2500.50",
            "forecast": "10700.00", "spent": null}],
 "lines": [{"line_key": "L1", "area_key": "yard", "label": "Gravel base",
            "item_ref": "W-12", "low": "500", "high": "1000", "basis": "quote",
            "committed": null, "paid": null, "forecast": "800", "payee": null}]}
```

One push is one `as_of` for both kinds, stored whole in one transaction; every push is
kept, and a later push for the same date wins on read. Money is a decimal string or
null: finite, under a trillion either way (at most 12 whole digits), with at most two
decimal places, as `-?\d{1,12}(\.\d{1,2})?`. Any other figure (`NaN`, `Infinity`,
`1E+1000000`, `12.345`) refuses the push with 422 `VALIDATION_ERROR`. A line names exactly one area, which must be one of the push's areas (a missing,
empty, list-valued, or unknown `area_key` gets 422). `item_ref` is a ref (`W-12`), a
former ID, or null; one that names no item is kept and listed in `unmatched`. The push
is outside the "tracker closed" switch.

Reply: the stored push, each figure a decimal string with two places (`"500"` comes
back as `"500.00"`).

```json
{"as_of": "2026-12-01", "received_at": "...", "areas": [...], "lines": [...],
 "unmatched": ["L3"]}
```

## The daily notice and the morning check (v1.17.8)

Both scopes are the `sync` role's.

### `GET /api/ext/v1/tracker/notices?date=YYYY-MM-DD` (scope `notices:read`)

```json
{"date": "2026-12-10",
 "notices": [
   {"person_id": "<alice>", "name": "Alice",
    "sections": [
      {"heading": "New since Dec 9",
       "lines": ["Clear the brush · Marked done by Bob",
                 "Add a gate spring · Proposed by checker"]},
      {"heading": "Needs you",
       "lines": ["Buy posts · Fence · Due Dec 1 · Late",
                 "Fence quote · Fence · Waits on: Oak Fence Co, asked Nov 2 · Asked Nov 2, no answer in two weeks. Ask again?",
                 "Paint the gate · Fence · Due Dec 15",
                 "and 1 more"]},
      {"heading": "On the Work page",
       "lines": ["1 to decide", "1 capture to file"]}],
    "reminders": [{"ref": "W-2", "text": "Buy posts"},
                  {"ref": "W-3", "text": "Fence quote"},
                  {"ref": "W-7", "text": "Paint the gate"},
                  {"ref": null, "text": "1 to decide"}]},
   {"person_id": "<bob>", "name": "Bob",
    "sections": [
      {"heading": "New since Dec 9", "lines": ["Paint the gate · Added by Alice"]},
      {"heading": "Needs you", "lines": ["Paint the gate · Fence · Due Dec 15"]},
      {"heading": "On the Work page", "lines": ["1 to decide"]}],
    "reminders": [{"ref": "W-7", "text": "Paint the gate"},
                  {"ref": null, "text": "1 to decide"}]}]}
```

One notice per person, as of the start of `date` in the household's time zone
(`HOUSEHOLD__TIME_ZONE`; default today there). It is the
person's first view, shorter: the same rule picks what needs them, in the same words.

`sections`, in this order, empty ones left out:

- `New since <day>`: the person's items that the other person or an agent changed on
  the day before `date`, newest first, each as "<title> · <what> by <who>" (Added,
  Proposed, Marked done, Dropped, Put on hold, Set open, Decided, Confirmed, Merged, or
  Changed). A quiet day has no such section.
- `Needs you`: the first view's Needs you (the person's late, flagged, and due-soon
  tasks, then Proposed items, then their other ready tasks), each as title, project
  and date, what it waits on, and its flag, else "Late".
- `On the Work page`: counts, each left out at zero: decisions they can make now ("2 to
  decide"), captures to file, changes held for them, agent changes on their items.
- `Tokens expiring`: "<name>: rotate it on the Settings page".

A section shows three lines, then "and n more". A title longer than one line on a phone
is cut at a word with "…". Dates are month names ("Dec 15"; the year only when it is not
the notice's year). Lines carry no ref. A notice with no sections has nothing to send.

`reminders` is the person's phone list: each task on their Needs you that they can mark
done (open, and theirs: its doer stands for them, else they own it), in Needs you's
order, with its `ref`; then one line with `ref` null for the decisions they can make
now, when there are any. A task whose doer is both people is on both lists. Tick or
untick a reminder by its ref (below); the decisions line has no tick, and opens the Work
page. An item that leaves the list no longer needs that person.

What the sync job changes:

- Send `sections` as they come; drop any handling of the old headings (Firm dues, To
  decide, Yours to do or mark done, Proposed: yes or no, Captured, to file, Held for
  you, Waiting on others).
- Build each person's phone list from their `reminders`, keyed by `ref` (null for the
  decisions line), instead of its own rule (a doer who is a person, decisions left out);
  take due date, notes, and link from the export by ref as before.

### `POST /api/ext/v1/tracker/items/{ref}/done` and `/undone` (scope `notices:reply`)

Body `{"person_id", "event_id", "at"}`. Reply `{"ref", "status", "state"}` with `state`
`applied` or `held`. Idempotent on `event_id`: a retried send gets the same reply and
lands once; an `event_id` already used by another kind of event (a capture, a tick, an
untick) is refused with 422. A tick marks a task or project done, never a decision
(422): a decision settles on the Work page. A tick marks the item done as that person with channel `notice`; an untick
reverses that person's own tick when nothing changed the item since, else it is held
for that person with both values. A person who neither owns nor does the item gets 403;
an unknown ref 404; a rule refusal (open work under it) 422. Changes are stamped when
they land; `at` (the phone's time) is kept with the event.

### `POST /api/ext/v1/tracker/captures` (scope `notices:reply`)

Body `{"person_id", "event_id", "text", "at"}`. Reply `{"id"}`. Idempotent on
`event_id`. The capture waits on that person's first view until it is filed (onto an
item or as a new one, by that person or by an agent through `file_capture`) or
dismissed with a reason; it is in the export's `captures`, with `filed_as` (a ref) once
filed. There is no ext route to file one: the sync job only sends captures.

### `GET /api/ext/v1/tracker/open-items` (scope `tracker:read`)

`{"items": [...]}`: every item that is open, on hold, or decided, each as the export
records it (doer, waiting on, asked on, booked date, firm due, and `flags`, where
`no_news` marks underway work with no change for 14 days). An `agent-read` or
`agent-write` token reads it; an `agent-write` token writes what it finds through the
MCP endpoint.
