# The ext API: the contract for jobs and agents

Routes under `/api/ext/v1` take a service token only (`Authorization: Bearer cfns_...`);
a session cookie never authenticates here, and a token never authenticates `/api/v1`.
Each route declares the scope it needs; a route that declares none refuses every token.
A version that removes a route, a field, a role, or an error names each in its "Before
and after" note below; other changes are additive. Money is a decimal string. Dates are
`YYYY-MM-DD`; a time is ISO 8601, and a client sends one with an offset (a capture's time sent without one is
accepted and read back without one).

Errors are `{"error": {"code", "message"}}`:

| Status | `code` | When |
|---|---|---|
| 401 | `AUTHENTICATION_ERROR` | A missing, unknown, expired, revoked, or rotated-away token (a rotated token works for its overlap, below) |
| 403 | `FORBIDDEN` | A token without the route's scope; a tick by a person who neither owns nor does the item |
| 404 | `NOT_FOUND` | A ref that names no item |
| 409 | `CONFLICT` | A write that breaks a stored record, such as a capture for a `person_id` that is no person |
| 422 | `VALIDATION_ERROR` | A refused request or row, or a body or parameter that fails its schema; the message names each failing field by path (`items.0.title: Field required`) |
| 422 | `LOOP`, `CONSTRAINT` | A link that would close a loop; a record that breaks a stored rule |
| 500 | `INTERNAL_ERROR` | A fault in the app |

The browser API answers a failed schema the same way, except that it refuses a name, title,
or source that is too long, and a bad lead time, in words with no path. The OpenAPI document
(`/api/openapi.json`) declares only the 200 and 422 responses of each route, and its
`info.version` is not the app's version (`/money/meta` gives that); the other statuses are
listed here. It is the final word on each field's name, type, and requiredness.

Clients call the canonical host, `https://couplefins.com`; any other host answers 308,
and a client may drop the header when it follows a redirect to another host.

A token near expiry gets `Couplefins-Token-Expires: YYYY-MM-DD` on each response: within
14 days of expiry, or in the last half of its life when that is shorter (a 7-day token
gets it from day 4). The header is absent otherwise. A token made without an expiry
lives 90 days; the longest is a year.

## Roles and scopes

A token has one role, fixed when it is made, and holds exactly that role's scopes: no
scope is chosen or added per token. Scopes follow the role and are not stored with the
token, so a change to a role's scopes reaches every live token of the role at once, with
no rotation. The roles, by who holds the token:

| Role | Held by | Scopes |
|---|---|---|
| `sync` | The sync job on the Mac: one token for all its calls | `home:read`, `home:export`, `notices:read`, `notices:reply`, `money:read`, `money:write` |
| `agent-read` | An agent that only reads, through the MCP endpoint | `home:read` |
| `agent-write` | An agent that reads and writes, through the MCP endpoint | `home:read`, `home:write` |

An `agent-read` or `agent-write` token acts for one person (`for_person_id`): an
agent's new project or decision is that person's unless it names another owner, and it
files that person's captures. Agents that share one token tell their changes apart by a
self-declared `agent_label` (The remote MCP endpoint, below). Any other role name,
`reader`, `money-push`, and `agent:<name>` among them, is refused when a token is made.

A rotated token keeps working for a 7-day overlap, or until its overlap is ended on the
Settings page, or until its own expiry if that comes first; then it answers 401.

When this ships: scopes follow the role, so a `sync` token made earlier holds the six
scopes above as soon as the app runs. A migration revokes every token of a removed role
(`reader`, `money-push`, `agent:<name>`); they answer 401 and cannot be rotated. Make a
new `agent-read` or `agent-write` token for each agent, and move the sync job's reader
and money-push calls to its one `sync` token.

## Before and after v1.20.0

For the authors of the sync job and of the agents on the MCP endpoint. The release is a clean break: no old path, scope, tool name, or batch kind
still works, and nothing redirects. Inputs and replies keep their shapes, but for the
export below.

Routes, under `/api/ext/v1`. The first path segment names the scope's resource. Each
moved route's OpenAPI `operationId` follows its new path (`get_home_export`,
`get_notices`, `get_money_meta`). An old path answers 404 to a GET and 405 to a
POST.

| Before | After |
|---|---|
| `GET /tracker/version` | `GET /home/version` |
| `GET /tracker/export` | `GET /home/export` |
| `GET /tracker/open-items` | `GET /home/open-items` |
| `GET /tracker/notices` | `GET /notices` |
| `POST /tracker/items/{ref}/done` and `/undone` | `POST /notices/items/{ref}/done` and `/undone` |
| `POST /tracker/captures` | `POST /notices/captures` |
| `GET /meta` | `GET /money/meta` |
| `GET /transactions` | `GET /money/transactions` |
| `GET /settlements` | `GET /money/settlements` |
| `GET /balances` | `GET /money/balances` |

`GET /token` and `PUT /money/snapshots` keep their paths.

Scopes. Roles keep their names, and scopes follow the role, so every live token holds
the new names at once, with no rotation; `GET /token` answers them.

| Before | After |
|---|---|
| `tracker:read` | `home:read` |
| `tracker:write` | `home:write` |
| `tracker:export` | `home:export` |
| `finance:read` | `money:read` |
| `snapshots:write` | `money:write` |

`notices:read` and `notices:reply` are unchanged.

The MCP endpoint keeps its URL (`https://couplefins.com/mcp`). The server names itself
`couplefins-home` (before: `couplefins-tracker`). An old tool name answers `NOT_FOUND`.

| Before | After |
|---|---|
| `search_work` | `search_items` |
| `get_work_item` | `get_item` |
| `list_work_phases` | `list_phases` |
| `update_work_item` | `update_item` |
| `add_work_item` | `add_item` |
| `set_work_date` | `set_item_date` |
| `choose_work_option` | `choose_option` |
| `add_work_blocker` | `add_blocker` |
| `set_work_party` | `set_party` |
| `set_work_place` | `set_place` |
| `add_work_place` | `add_item_place` |
| `end_work_place` | `end_item_place` |
| `set_work_phase` | `set_phase` |
| `move_work_item` | `move_item` |
| `apply_work_batch` | `apply_batch` |

- `list_captures` and `file_capture` keep their names.
- `apply_batch`'s change kinds: `set_work_phase` is `set_phase`, `move_work_item` is
  `move_item`, `merge_work_item` is `merge_item`, and `update_work_item` is
  `update_item`. An old kind refuses the batch.
- Each description says Home where it said the work tracker or the Work page. A write
  that changes or ends what is there lists `destructiveHint: true` (before: every write
  listed `false`).
- Links in replies (`url`, `undo_url`) open `/home/...` pages (before: `/work/...`). An
  old `/work` link lands where any unknown path does.
- claude.ai keeps a connector tool's permission by the tool's name, so each renamed
  tool starts from the default. `docs/deployment.md` gives the steps for the release.

The export (`GET /home/export`):

- `priority_lists` is gone, and with it the `ExportPriorityList` and `ExportStep`
  records in the OpenAPI document.
- A change's `record_table` is now `record_kind`, and its value names the kind of
  record, not its table: `work_items` is `item`, `work_links` is `blocker`,
  `work_item_dates` is `item_date`, `work_item_places` is `item_place`, `parties` is
  `party`, `places` is `place`, `work_phases` is `phase`, and `work_captures` is
  `capture`. Changes recorded before the release carry the new values too.

The daily notice: the section heading "On the Work page" is now "On the Home page". Its
lines are unchanged.

## Any live token

### `GET /api/ext/v1/token` (scope: any live token)

```json
{"name": "frigg-sync", "role": "sync",
 "scopes": ["home:read", "home:export", "notices:read", "notices:reply",
            "money:read", "money:write"],
 "expires_at": "2027-03-10T07:42:34Z"}
```

## The remote MCP endpoint for agents (v1.17.3)

`POST https://couplefins.com/mcp`, Streamable HTTP, stateless (no session id). It serves
the 2026-07-28 revision (each request carries `MCP-Protocol-Version`, `Mcp-Method`, for a
tool call `Mcp-Name`, and the `_meta` envelope) and the 2025 handshake revisions
(`initialize` first). Only an `agent-read` or `agent-write` token is accepted; any
other token, a cookie, or no token gets 401 with `WWW-Authenticate: Bearer realm="couplefins",
error="invalid_token"`. The sync job does not use it.

A person's own Claude app (claude.ai on the web, desktop, and mobile) reaches the endpoint
as a custom connector, with an agent-write token that acts for that person entered as its
API key and sent as Authorization: Bearer. A connector's header can't be changed once
added, so a rotation means adding the connector again within the overlap. Each tool's
description carries the conventions an agent with no other rules needs: name items by
title to a person, say a change before writing it, give the source as who, where, and
when, put no amount in a title or field, and report each field's outcome.

| Tool | Scope | Does |
|---|---|---|
| `search_items` | `home:read` | `{query, type, state, open_only}`, all optional (`open_only` defaults true): items with their computed state, filtered by text in the title or notes, type, state |
| `get_item` | `home:read` | `{item}`: one item in full, with dates, blockers, places, children, history |
| `list_captures` | `home:read` | No input: the open captures of the person the token acts for: `{captures: [{id, text, captured_at}]}` |
| `update_item` | `home:write` | `{item, changes, expect, why, source, agent_label, dry_run}`; every field applies at once, or a rule broken refuses the call |
| `add_item` | `home:write` | `{type, title, parent, fields, why, source, agent_label, dry_run}`; the item lands open |
| `set_item_date` | `home:write` | `{item, kind, value, expect, why, source, agent_label, dry_run}`; applies at once |
| `choose_option` | `home:write` | `{decision, options, outcome, why, source, agent_label, dry_run}`; records a decision's choice as the token's person; applies at once (v1.19.0) |
| `reopen_decision` | `home:write` | `{decision, why, source, agent_label, dry_run}`; reopens a decided or final decision when an owner asks, whose words `why` quotes; applies at once (v1.21.1) |
| `add_blocker` | `home:write` | `{item, blocker, why, source, agent_label, dry_run}` |
| `end_blocker` | `home:write` | `{item, blocker, why, source, agent_label, dry_run}`; ends the blocker between the two; applies at once (v1.20.10) |
| `file_capture` | `home:write` | `{capture, item, type, title, parent, why, agent_label, dry_run}`; files one capture onto an item or as a new item, which lands open |
| `set_party` | `home:write` | `{party, name, kind, other_names, member_of, trade, license, reach_by, referred_by, person_id, why, source, agent_label, dry_run}`; adds a party (no `party`) or changes the one named; applies at once (v1.18.0; the last five v1.19.0) |
| `merge_party` | `home:write` | `{party, into, why, source, agent_label, dry_run}`; retires `party`, a duplicate, into `into`, which stays; applies at once (v1.20.2.2) |
| `set_place` | `home:write` | `{place, name, other_names, part_of, area_key, why, source, agent_label, dry_run}`; adds a place (no `place`) or changes the one named; applies at once (v1.18.0; `area_key` v1.19.0) |
| `add_item_place` | `home:write` | `{item, place, why, source, agent_label, dry_run}`; puts the item at the place; applies at once (v1.18.0) |
| `end_item_place` | `home:write` | `{item, place, why, source, agent_label, dry_run}`; ends the item at the place; applies at once (v1.18.0) |
| `explain_joint_paybacks` | `home:read` | No input: `{definition}`, the text of [advances.md](advances.md): how a purchase the joint account pays back is counted. Rules only, no amounts (v1.21.0) |
| `list_phases` | `home:read` | No input: the phases in order, `{phases: [{id, name, position, starts_on, ends_on}]}` (v1.19.0) |
| `set_phase` | `home:write` | `{phase, name, position, starts_on, ends_on, why, source, agent_label, dry_run}`; adds a phase (no `phase`) or changes the one named; applies at once (v1.19.0) |
| `move_item` | `home:write` | `{item, type, parent, why, source, agent_label, dry_run}`; a new parent or type, the ref and status kept; applies at once (v1.19.0) |
| `apply_batch` | `home:write` | `{changes, why, source, agent_label, dry_run}`; phases, moves, merges, and items' phase, priority, and position, all kept or none (v1.19.0) |
| `undo_batch` | `home:write` | `{batch, why, source, agent_label, dry_run}`; takes back a whole `apply_batch`, all or nothing (v1.20.5) |
| `delete_item` | `home:write` | `{item, why, source, agent_label, dry_run}`; erases an item, everything under it, and every trace of them; no undo (v1.20.6) |

A token sees only the tools its scopes allow: `agent-read` the five read tools,
`agent-write` all twenty-three. A write tool called with an `agent-read` token answers
`FORBIDDEN` and writes nothing; an unknown tool answers `NOT_FOUND`. The server names
itself `couplefins-home`.

Each listed tool carries annotations, which a client such as claude.ai groups tools by:
the five read tools are `readOnlyHint: true`, `destructiveHint: false`; `add_item`,
`add_blocker`, `add_item_place`, and `file_capture`, which only add, are
`readOnlyHint: false`, `destructiveHint: false`; every other write, which changes or
ends what is there, is `readOnlyHint: false`, `destructiveHint: true`. They are hints:
the scope check and the rules guard the records.

Each tool's listed `inputSchema` is the one its arguments are checked against before
anything runs: a missing, unknown, or mistyped argument (a field of `changes` or
`fields` included) is refused. A refusal is a result with `isError: true` and the ext
routes' error body, `{"error": {"code", "message"}}`, with the ext routes' codes
(`VALIDATION_ERROR`, `LOOP`, `NOT_FOUND`, `FORBIDDEN`, `INTERNAL_ERROR`) and, for a
field, its path: `changes.lead_time_days: Input should be a valid integer, unable to
parse string as an integer`.

`dry_run` defaults to true: a dry run is the call itself, rolled back, so it runs every
check the call runs (a field given twice, a missing parent, a loop, a bad label) and
keeps nothing; a ref it draws for a new item stays used. Every write needs `why`;
every write but `file_capture` needs `source`; `item` is a ref (`W-12`) or a former ID.
`add_item` refuses a field given both beside `fields` and in it (`title` beside
`fields.title`; `fields.status` too). `fields` and `changes`
take these fields: `title`, `status`, `owner_person_id`, `doer_party_id`,
`waiting_on_party_id`, `asked_on`, `expect_by`, `target`, `firm_due`,
`firm_due_set_by_party_id`, `lead_time_days`, `area_key`, `shared_with`, `notes`, `pick`,
`decided_by`, `outcome`, `fallback_option_id`, `replaces_id`, `phase_id`, `priority`,
`position`. A type or a parent moves with `move_item`; a merge is not a
field here, and any other name is refused as unknown.

`agent_label` is optional: a short name the agent gives itself, 1 to 40 letters, digits,
spaces, dots, dashes, or underscores, starting with a letter or digit (trimmed; empty
counts as none). Any other value refuses the call, which writes nothing. Each change the
call records keeps it beside the token's name and role, and the history, the review of
agent changes, and the export show it. It is self-declared: the app does not check it,
so it tells apart agents that share one token and proves nothing about who wrote. The
token's name is the only identity the app vouches for.

Replies are one JSON object in the result's text:

- `search_items`: `{"count", "items": [{"ref", "type", "title", "status", "state",
  "flags", "parent", "owner", "target", "firm_due", "former_ids", "phase", "priority",
  "position", "url"}], "truncated"}`; at most 60 items, `truncated` true when there are more.
  The items come in the Home pages' order (Order, below).
  `phase` is the project's phase by name, or null.
- `get_item`: the search item's keys (`url` among them), with `notes`, `health`, `decide_by`, `dates`
  (`{kind: {value, source}}`), `blocked_by`, `under`, `places`, and `history` (the 20
  newest changes, each `{at, field, old, new, why, by}`).
- `update_item`: `{"ref", "dry_run", "fields": [{"field", "outcome", "old",
  "new"}]}`, where `outcome` is `applied`, or `would apply` on a dry run.
- `add_item`: `{"dry_run": false, "ref", "status"}`; on a dry run
  `{"dry_run": true, "would_create", "status"}` with the type and the status it would
  land at.
- `set_item_date`: `{"dry_run", "kind", "outcome", "old", "new"}`, `outcome` `applied`
  (`would apply` on a dry run).
- `choose_option`: `{"dry_run", "outcome", "ref", "status"}`, `status` the
  decision's after the choice (`final`), `outcome` `applied` (`would
  apply` on a dry run).
- `reopen_decision`: `{"dry_run", "outcome", "ref", "status", "was", "reopened": [{"ref",
  "title", "type", "was"}]}`: `status` the decision's now (`open`) and `was` the one it
  had; `reopened` lists each option and piece of work under it that opens again, with the
  status it had.
- `add_blocker`: `{"dry_run": false, "linked": true}`, or `{"dry_run": true,
  "would_link": true}`; a link that exists answers `linked` and adds nothing.
- `end_blocker`: `{"dry_run", "ref", "blocker", "ended"}`, `ref` and `blocker` the two
  items' refs; `would_end` in place of `ended` on a dry run. It is false, with nothing
  changed and no links, when `blocker` does not block the item itself. An item also waits
  on what blocks the items above it: that blocker ends on the item that has it. A blocker
  that was merged still goes by its own ref, as `get_item`'s `blocked_by` shows it.
- `file_capture`: below.
- `set_party`: `{"dry_run", "added", "party": {"id", "name", "other_names", "kind",
  "trade", "license", "person_id", "member_of", "reach_by", "referred_by"}}`, each of
  the last three `{id, name}` or null; `set_place`: `{"dry_run", "added", "place":
  {"id", "name", "other_names", "area_key", "part_of"}}`. `added` is true when the call
  adds the record; `id` is null on a dry run that adds one.
- `add_item_place`: `{"dry_run": false, "ref", "place": {"id", "name"}, "placed": true}`,
  or `"would_place": true` on a dry run; an item already at the place answers `placed` and
  adds nothing. `end_item_place`: the same with `"ended": true` or `"would_end": true`;
  an item not at the place answers `ended` and changes nothing.

Parties and places (v1.18.0). `party`, `place`, `member_of`, `reach_by`, `referred_by`,
and `part_of` name a record by its id, its name, or one of its other names, case and
outer spaces ignored: a name that fits none answers `NOT_FOUND`, and one that fits several
answers `VALIDATION_ERROR` with their ids. A party names a party and a place a place.
With no `party` (or `place`), the call adds one and needs `name` (and a party's `kind`);
with one, it changes the fields the call names and needs at least one. A name or other
name is one line; outer spaces are trimmed and a blank one is refused. `other_names`
replaces the list (`[]` clears it); `member_of`, `reach_by`, `referred_by`, or
`part_of` null clears it; `name`, `kind`, and `other_names` are never null. `trade`,
`license`, and `area_key` are one line, trimmed, and blank or null clears them, as the
Home page's forms do; `area_key` is a key of the outside plan model's areas and is not
checked against them. `person_id` links the party to a person of the household (an id
from `get_item`'s owner or the export), so a task the party does reaches that
person's list; one that is no person answers `NOT_FOUND`, and one another party
already is answers `VALIDATION_ERROR` with that party's id. A name or other name another
record of its kind already holds is refused with that record's id (`A party named Oak
Fence Co exists (<id>): change that one`), so a check that runs twice adds one record.
A place or a group inside itself is refused. Each changed field is recorded on the party
or place with the agent, its label, the why, and the source; an item's place is recorded
on the item (field `place`), as `get_item`'s history shows. Each change undoes
on the review page (v1.19.1), as below; a party or place the agent added has no undo,
since nothing is deleted.

Merging parties (v1.20.2.2). `merge_party` makes two entries of one person or firm one:
`party`, the duplicate, is retired into `into`, which stays. Each is an id, name, or
other name. In one transaction:

- Every item that names the duplicate (`doer_party_id`, `waiting_on_party_id`,
  `firm_due_set_by_party_id`), done work included, and every party that does
  (`member_of`, `reach_by`, `referred_by`) names the kept party. A link from one of the
  two to the other is dropped.
- The kept party takes the duplicate's name and other names as other names, and its
  value for each field the kept party has blank. Where both have a value, the kept
  party's stays, and `not_carried` lists the duplicate's.
- The duplicate stays in the database, merged into the kept party, with its history and
  its page (`/home/people/<id>`, "Merged into"). It leaves the lists, the pickers, and
  the export's `parties`; its id can still be in the export's `changes`. A write that
  names its id is refused with the kept party's id.

Refused: a party into itself or one already merged, two parties that are each a person of
the household, and a group that would be inside itself. Reply: `{"dry_run", "outcome",
"party", "merged": {"id", "name"}, "moved": {"items": [{"ref", "title", "fields"}],
"parties": [{"id", "name", "fields"}]}, "not_carried": [{"field", "kept", "dropped"}]}`,
`party` the kept party as `set_party` answers it and `outcome` `applied` (`would apply`
on a dry run).

Each field moved is a change on its own record. One Undo takes back the whole merge, from
any of its lines on either person's review page. It writes nothing when a field the merge
set has changed since, or when the kept party was itself merged on.

`file_capture` files one open capture of the person the token acts for, in one write:
onto an existing item (`item`, a ref or former ID), or as a new item (`type`, `title`,
and `parent` but for a project); give one or the other. A new item lands open; a new
project or decision belongs to the capture's person. It
takes no `source`: the capture is the source of every change it records, as "Captured
on the daily notice, YYYY-MM-DD". It records the capture's words on the item (field
`capture`, with the capture's id as `value_read`) and the item on the capture (field
`filed_as`), and the capture leaves `list_captures` and the To file view of the Home
pages' Inbox. It
answers `{"dry_run", "capture", "ref", "new", "status"}`; on a dry run for a new item
`ref` is null and `status` is the one it would land at. Filing onto an item changes none
of its fields. A capture already filed or dismissed, or another person's, is refused.
Only a person dismisses a capture, on the Home page, where either person files or
dismisses either person's captures; the agent tools are unchanged by that.

Every agent write applies at once (v1.19.0), on any item, whoever owns it, from either
person's token, or is refused when it breaks a rule. Nothing waits for a person's yes.
Each change is in the change log with the agent, its label, the why, and the source,
and every agent write undoes in one step on the review page (`/home/review`):

- A write to an item's fields, dates, blockers, or places: on the review page of the
  item's owner, or of its owner before the write when the write moved it or changed its
  owner. A date comes back with its source; a blocker or place the agent added ends, and
  one it ended comes back (dates, blockers, and places since v1.19.1).
- A write to a party, place, or phase: on either person's review page (v1.19.1); its
  fields get back the values it replaced. One the agent added has no undo: nothing is
  deleted.
- Undo writes nothing when what the write set changed since; the page shows both values.
- An agent takes back a whole batch with `undo_batch` (v1.20.5).
- `delete_item` has no undo (v1.20.6, below).

Links (v1.19.1; v1.20.2 below). Each item `search_items` lists, and the item `get_item`
reads, carries `url`, the full link to its page in couplefins: a task, project, or
decision on its own page (`/home/tasks/<id>`, `/home/projects/<id>`,
`/home/decisions/<id>`); an option, which has no page, on its decision's. Every write
that is not a dry run answers `url`, the page of what it changed (the item's page;
`/home/people/<id>` for a party, `/home/places/<id>` for a place; none for a phase, a
batch, or `undo_batch`), and `undo_url`, the review page that lists the change, with an
Undo unless the write added a party, place, or phase. Links use the canonical host
(`https://couplefins.com/...`).

- A new item lands open. A new project or decision with no `owner_person_id` in
  `fields` is owned by the person the token acts for.
- `expect` is the value the agent read. A field or date whose value changed since
  applies anyway, as a person's write does, and the change keeps the value read beside
  the value it replaced.
- Refused, and nothing kept: a status move that is never allowed (below), a rule
  broken (an owner on a task, a decider on a task, an open task with no project above
  it, a loop, open work under a done item), and `decided_by` `not_recorded` (only the
  import of v1.17 set it).

Choosing (v1.19.0). `choose_option` records a decision's choice, as the Home page's
"Record a choice" does, for the person the token acts for, who asked for it: the options
named in `options` (refs) are decided, the others and their open, on-hold, or Proposed
work are dropped, and the decision lands `final` whatever its `decided_by` says, so no
one is asked to confirm it. A pick-one decision takes one option; a decision with no options takes
`outcome` in words. Refused: a decision that is final (reopen it first,
below), dropped, or Proposed, an option not the decision's, no option for a decision that has some, two
for a pick-one decision. The decision's owner undoes it on the review page, which
reopens the decision as Reopen does.

Reopening (v1.21.1). `reopen_decision` reopens a decided or final decision, as the Home
page's Reopen does, only when an owner asks for it. `why` quotes the owner's own words in
quotation marks (straight or curly), and `source` says who said them, where, and when; a
`why` with no quote, or one that quotes only a title, is refused, on a dry run too. The app can't check that the words were
said: it keeps them on each change, with the agent, its label, and the person the token
acts for, where the review page shows them beside the Undo. The decision and its options
are open again, and so is dropped work under the options that has no `started` date. The
`outcome` text stays, and what waits on the decision waits again. Refused: a decision
neither decided nor final. One Undo on the review page, from any part of the reopening,
gives the decision, its options, and their work the statuses they had, and the choice
stands as made by who made it; it writes nothing once one of those statuses, the
`outcome`, or what is under the decision changed.

Phases and order (v1.19.0). A phase is a stage of the household's work: a name, a
`position` (its place in the order, 0 or more), and an optional `starts_on` and
`ends_on` (an end before the start is refused). A project names
its phase (`phase_id`) and its `priority` within it: `must`, `should`, `could`, or
`wont`. Only a project has a phase and a priority; any other item is refused (`Only a
project has a phase and a priority`). Each applies at once through `update_item`.

Order (v1.20.3). Every item has a `position`, its place in its group, from 0. A project's
group is its phase and priority (no phase and no priority are groups too); any other
item's group is its parent. In each group the positions run 0, 1, 2, … with no gap and no
tie; the server keeps them so on every write. A group holds every item in it, done,
dropped, and merged ones too, which a Home page or a search of open items leaves out: the
positions a list shows can skip numbers, and an item's number can be higher than its place
on the page.

- `position` in `update_item`, `add_item`'s `fields`, and `apply_batch`'s `update_item`
  is an insert: the item takes that place and the items from there on move down one. A
  position past the end, or null, puts it last; neither is refused. A position is 0 to
  2147483647.
- A write that changes an item's group (a project's `phase_id` or `priority`; a parent or
  type with `move_item`) puts it last in the new group, unless the same `update_item`
  gives `position`. `update_item` then answers `position` among its `fields`, though the
  call did not name it. `move_item`'s `cleared` never lists `position`.
- `apply_batch` runs its changes in order: a group takes the order sent when its items
  come with positions 0, 1, 2, ….
- Only the item that moved gets a `position` change in the log; in a new group it gets one
  even when the number is the same. The items that shifted get a new number and no change.
  Read an item's place from `position`, never by replaying `changes`.
- `search_items` lists items in the Home pages' order: phase (in phase order, no phase
  last), then priority (`must`, `should`, `could`, `wont`, none last), then position, each
  project followed by the items under it by position. `get_item`'s `under` is in position
  order. The export stays sorted by ref.
- Undo puts the item back at its old place in its old group. A `position` changed since
  does not stop an undo, since an item's number shifts when another item in its group
  moves. An undo of a place alone puts the item at that number in the group it is in now.

The tools for phases and order:

- `set_phase` adds a phase with `name` and `position` (and `starts_on`,
  `ends_on`), or changes the one `phase` names, by id or name as parties and places are
  named, setting only the fields given (`starts_on` or `ends_on` null clears it). A name
  another phase holds is refused with its id. A phase is never removed. Reply:
  `{"dry_run", "added", "phase": {"id", "name", "position", "starts_on", "ends_on"}}`,
  `id` null on a dry run that adds one.
- `move_item` gives an item a new `type` and `parent` (a ref; none for a project),
  as the Home pages' move does; the ref and the status stay. What no longer fits is
  cleared, each as a recorded change: a decision's `pick` when it becomes another type, an
  owner off anything but a project or decision, and a phase and priority off anything but
  a project; `cleared` lists each. It applies at once, whoever owns the item or the
  new parent. A step made a project or decision keeps its owner, else the token's person
  owns it. A done item never becomes a decision or option. Reply: `{"dry_run",
  "outcome", "ref", "type", "status", "parent", "was": {"type", "parent"}, "cleared":
  {field: old value}}`, `outcome` `applied` (`would apply` on a dry run).
- `apply_batch` takes `changes`, 1 to 500, each with a `kind`:
  `set_phase` (as that tool, without why and the rest), `move_item` (`item`,
  `type`, `parent`), `merge_item` (`item` closes Merged into `into`, which stays),
  or `update_item` with `item` and only `phase` (a phase's id or name; null takes
  the project out), `priority`, or `position`. Any other kind or field is refused before
  anything runs. Each change applies at once. A merge needs everything under the merged
  item closed and the kept item open; the kept item takes the merged item's ref and
  former IDs as its own former IDs; a merged item is never merged again.
  The changes run in order in one transaction, so a later change can name a phase an
  earlier one added; every one is kept, or the first refusal keeps nothing and names it
  by index (`changes.3: No item W-999`). Reply: `{"dry_run", "count", "changes":
  [...], "batch"}`: `batch` is the id `undo_batch` takes, null on a dry run and when the
  batch changed nothing; `changes` holds one result per change in order, each with
  `kind` and `outcome` (`applied`, or `would apply` on a dry run) and the reply of its
  tool: `added` and `phase`; `ref` and `fields` (`[{field, old, new}]`, `new` null on a
  dry run for a phase the same dry run adds); `ref`, `type`, `status`, `parent`, `was`,
  and `cleared`; or `ref` and `into`.
- Undo: `undo_batch` takes back the whole batch that `batch` names, the id `apply_batch`
  answered. In one transaction it undoes the batch's changes, the last first, with the
  review page's undo. Every item is back in its group at the place it had, with its type,
  parent, owner, pick, phase and priority. A merged item is back at the status it had,
  merged into nothing, with its former IDs. A phase gets back the fields the batch
  changed. A phase the batch added stays, since nothing is deleted, and the reply lists it
  under `left`. The batch's changes take state `undone`, except those of a phase it
  added. Each change the undo records names the one it reverses (`reverses_change_id`)
  and carries this call's agent, label, why and source. Like any agent write, the undo is
  on the review page, with an Undo per item, except an unmerge.
- Refused, with nothing undone, when:
  - something the batch set holds another value now. Every such field is named with both
    values: "Changed since this batch, so nothing was undone: W-12 owner_person_id: batch
    …, now …". A position does not count: an item's number shifts when another item in
    its group moves, so the items go back to the places they had, and one moved since may
    sit a place off.
  - a merge cannot be undone because what it merged into, or the item's parent, merged
    since.
  - part of the batch was undone on the review page (each named).
  - the batch is undone already.
  - the id names no agent's change to items and phases ("This id names no batch"). An
    unknown id is `NOT_FOUND`.
- Any `agent-write` token may take back any agent's batch. An agent write applies to any
  item, whoever owns it, from either person's token, and the undo sets only values the
  batch replaced, under the same rules.
- Each item's part of a batch, and each move, still undoes on its owner's review page, as
  before.
- Reply: `{"dry_run", "outcome", "batch", "restored": [...], "left": [{"id", "name"}]}`.
  - `outcome` is `applied` (`would apply` on a dry run).
  - `restored` has one entry per item or phase, in the order the batch first changed it:
    `{"ref", "fields"}` or `{"phase": {"id", "name"}, "fields"}`.
  - `fields` is `[{field, old, new}]`: `old` is the value the batch left, `new` the value
    back. Fields come in the order the batch first changed them.
  - `undo_url` comes with it when not a dry run.

Before and after v1.18.0, for the authors of agents on this endpoint (none calls the new
tools today):

- Before: an agent could set `doer_party_id` or `waiting_on_party_id` only to a party a
  person had added, read its id from `open-items`, and could not add or change a party
  or a place, or put an item at a place.
- After: four new tools, above. Every tool that existed keeps its inputs, replies, and
  tiers. An `agent-write` token lists twelve tools instead of eight; a
  client that checks the list for an exact set adds the four. `set_party` answers
  the party's id, which `doer_party_id` and `waiting_on_party_id` take.
- To record a contractor a message names: `set_party` with `name`, `kind`, and the
  message as `source` (a dry run first, as for any write); a refusal that the name is in
  use gives the existing party's id. To put work at a place: `set_place` if the
  place is new, then `add_item_place`.
- Every tool's description changed: each now carries the conventions above for an agent
  with no other rules, such as a person's own Claude app. No input, reply, scope, or
  tier changed, so a client written against the shapes needs no change.

Before and after v1.19.0, for the authors of agents on this endpoint, frigg and muninn
among them:

- Before: an agent's change applied at once, was held for the person the token acts
  for, or was refused, by a tier per field and status move. Held changes, and the
  Proposed items an agent made, waited for that person on the review page. No phases;
  an agent could not order work, move an item, or change its type.
- After, nothing is held, and every agent write applies at once or is refused for a
  broken rule (above). In detail:
  - `update_item`: title, owner, target, area, sharing, notes, a decision's
    settings, `status` `dropped`, and a stale `expect` now apply. An agent makes every
    status move a person makes: it reopens done or dropped work, answers a Proposed item
    (`open` or `dropped`), and starts a new item on hold. Each field's reply has no
    `reason` key, and `outcome` is only `applied` or `would apply`: `held`, `would
    hold`, and `refused` are gone (a refusal is an error for the whole call).
  - `add_item`: the `proposed` argument is gone and refused as unknown; every new
    item lands open, and a new project or decision is owned by the owner given, else
    the token's person.
  - `set_item_date`: a stale date applies; `outcome` is never `held`.
  - `file_capture`: a new item lands open.
  - `set_party` takes `trade`, `license`, `reach_by`, `referred_by`, and
    `person_id`; `set_place` takes `area_key`. Their replies add those fields.
  - Five new tools: `list_phases`, `set_phase`, `move_item`,
    `apply_batch` (which also merges), and `choose_option`, which records a
    decision's choice (refused to agents before). `update_item` and
    `add_item` take `phase_id`, `priority`, and `position`. `search_items` and
    `get_item` answer `phase`, `priority`, and `position`, and the export adds the
    same three to each item and a `phases` list. An `agent-read` token lists four tools
    instead of three and an `agent-write` token seventeen instead of twelve; a client
    that checks the list for an exact set adds the new ones. Moves and merges apply at
    once, on any item, whoever owns it: nothing is held for the item's owner.
  - The review page's held list, settle, and Yes to all are gone, with their routes
    (`GET /api/v1/work/held`, `POST /api/v1/work/changes/{id}/settle`, `GET
    /api/v1/work/review/agents`, `POST /api/v1/work/review/yes-to-all`). The first
    view's `held` count, each Work item's `held` list, and the daily notice's "N changes
    held for you" line are gone. The change log's state `held` is gone: the migration
    marks every change still held `withdrawn`, kept and not applied.
  - The tick and untick reply (`POST .../done`, `/undone`) is `{"ref", "status"}`:
    `state` is gone. An untick reopens an item that is still done, to its status before
    that person's tick, and changes nothing otherwise. The Work page's undo of a Done
    answers `{"status"}` the same way.
- To load phases and put the work in order: `list_phases` and `search_items` to read
  what is there, then one `apply_batch` with the phases first, then the moves and
  merges, then each project's phase and priority and each step's position, as a dry run
  first.

Before and after v1.19.1, for the authors of the sync job and the agents on this
endpoint, frigg and muninn among them:

- Removed: `POST /api/ext/v1/tracker/import` and `GET /api/ext/v1/tracker/checks`, with
  the CLI's `tracker checks`; the `importer` role and the `import:write` scope (a
  migration revokes every importer token); the 409 errors `TRACKER_CLOSED` and
  `TRACKER_OPEN`; and the health field `tracker_open`. The tracker is always open: the
  `TRACKER__OPEN` setting is gone, every write is allowed, and Work always shows in the
  navigation. A client that read `tracker_open` or handled the 409s drops that code.
- Added to replies: `url` on every item from `search_items` and `get_item`, and
  `url` and `undo_url` on every write that is not a dry run (Links, above). No input or
  other reply key changed.
- Undo: an agent's change to an item's dates, blockers, or places, or to a party,
  place, or phase, is now on the review page with an Undo; the review list (`GET
  /api/v1/work/agent-changes`) gains those writes and an `undoable` key on each. Since
  v1.20.2 the review page reads `GET /api/v1/home/review`, where a row has no
  `undoable` key and shows Undo when it can be undone.

Before and after v1.20.2, for the authors of the sync job and the agents on this
endpoint: no route, scope, tool, input, or reply key changed. Two link values did, as
the Home pages gained a page per record, and so did a date's words in the notice and
when a project is late:

| What | Before | After |
|---|---|---|
| A task's `url` (`search_items`, `get_item`, item writes, chat) | `/home/projects/<project>#item-<id>`; under an option not chosen, `/home/decisions/<decision>` | `/home/tasks/<id>` |
| The `url` of a `set_party` or `set_place` reply | `/home/records` | `/home/people/<id>` or `/home/places/<id>` |
| A date in a notice line | "Dec 15", with the year when it falls in another year than the notice's day | "Dec 15", with the year ("Jan 5, 2028") only when it is more than six months before or after the notice's day |
| A project's `health` | `late` when the project or a live task under it is late | also `late` when a live decision under it is late |

A project's, decision's, or option's `url` and every `undo_url` are as before. Dates
in tool replies and the export stay ISO (`YYYY-MM-DD`), as before. A client that took a
task's project from its `url` follows its `parent` up instead.

Before and after v1.20.2.1, for the authors of the sync job and the agents on this
endpoint (none sends or reads the field in code):

- Before: an item had `miss_cost`, what missing its firm due costs: in the export's
  items, as a field of `add_item`'s `fields` and `update_item`'s `changes`, and in a
  write's reply when the write set it. A firm due needed who set it and what a miss
  costs.
- After: the field is gone from the export and every reply, and a write that names it
  is refused as unknown (`VALIDATION_ERROR`, path `changes.miss_cost` or
  `fields.miss_cost`). A firm due needs who set it. Each value an item held was
  appended to its notes on a new line, "If the firm due is missed: …", recorded as a
  notes change by the system (actor kind `system`, channel `migration`), so the version
  moved once. A past change to the field stays in the log and the export as written.
- Added: a change's `channel` can be `migration`, a change a migration made; the export
  and the OpenAPI document list it. A client that checks the channel against a fixed
  set adds it.

Before and after v1.20.2.2, for the authors of the sync job and the agents on this
endpoint:

- Before: no tool merged two parties; `merge_item` in `apply_batch` takes items only.
- After: one new tool, `merge_party`, above. Every other tool keeps its inputs and
  replies. An `agent-write` token lists eighteen tools instead of seventeen; a client that
  checks the list for an exact set adds the one.
- A party can leave the export's `parties`: once merged, only `changes` names its id. The
  items and parties that named it name the kept party.

Before and after v1.20.3, for the authors of the sync job and the agents on this
endpoint:

- Before: only an item under another had a position, and a project's was refused (`Only an
  item under another has a position`). A step's position was stored as given, ties were
  allowed, and null cleared it. `search_items` and `under` came by ref. A move cleared the
  position, and its undo kept a position set since.
- After: as "Order" above. No route, scope, tool, input, reply key, or annotation changed.
- Every item has a position now, whatever its type or status: projects with no phase or no
  priority, options, and proposed, on-hold, done, dropped, decided, final, and merged items
  too. A merged item keeps its place in its group. The export's `position` stays an
  integer or null in the schema; no write leaves a null.
- The migration numbered every group in the order the Home pages showed (projects:
  underway first, then forecast, then title; items under another: their stored position,
  then when they were added). It recorded no change, so `GET /home/version` did not move:
  fetch the export once after the deploy.

Before and after v1.20.4, for the authors of the sync job and the agents on this
endpoint: no route, scope, tool, reply key, or annotation changed. Two fields of
`update_item`'s `changes` and `add_item`'s `fields` take other values:

- `lead_time_days` is 0 to 3650, and the tools' input schemas give that maximum. A larger
  number is refused (`VALIDATION_ERROR`, by path). Before, there was no maximum.
- Null `notes` in `changes` clears the notes. Before, the call failed.

The change log, which the export carries, can hold three new things:

- A person's own change to a date, a party, or a place can have state `undone`, followed by
  the change that reverses it (`reverses_change_id`), as a person's change to an item could
  since v1.20.3.
- A person's change to a date can have `value_read`, the date they saw before the change.
- A chase made with one press has the why `Chased today`.

Before and after v1.20.5, for the authors of the sync job and the agents on this endpoint:

- Before: to take a batch back, an agent sent a second `apply_batch` with the old values,
  the last change first. It read each moved item's `position` with `get_item` before the
  batch. That recipe gave the wrong order in some batches. With steps A, B, C, a batch
  that moves A out, then B, was put back as A, C, B. It also could not give back an owner
  or a decision's pick a move cleared, and could not reverse a merge.
- After: `apply_batch` answers `batch`, an id. `undo_batch` takes it and takes the whole
  batch back exactly, or refuses, names what changed since, and changes nothing. Drop the
  recipe: send `undo_batch` with `batch`, as a dry run first. No other input changed.
- An `agent-write` token lists nineteen tools instead of eighteen. A client that checks
  the list for an exact set adds the one.
- `move_item`'s `cleared`, and a move's `cleared` in `apply_batch`, list `pick` when a
  decision becomes another type. Before, the pick was cleared and recorded but not listed.
- The descriptions of `apply_batch` and `move_item` changed; the recipe is gone.
- The change log, which the export carries: an undone batch's changes have state `undone`.
  The undo's changes are the agent's, each with `reverses_change_id`. Both existed before,
  from a person's Undo and an agent's No. The undo's writes are a run like any agent's
  writes (`RUN_GAP`): by the same token within ten minutes, they join the batch's run,
  whose undone changes the notice leaves out. The CLI's undo count per token counts the
  batch under the token that wrote it.

Every other difference an agent sees: none. No route, scope, or role changed, and no
other tool's input or reply changed.

Before and after v1.20.6, for the authors of the sync job and the agents on this endpoint:

- Before: nothing deleted an item; an item ended Done, Dropped, or Merged.
- After: `delete_item` erases an item an owner says never should have been there, for
  good. A change of mind stays a drop with `update_item`. It takes `item` (a ref) and
  the usual `why`, `source`, `agent_label`, and `dry_run` (default true). The item goes
  with every item under it, and with every trace of them: dates, blockers (each by
  which one blocked an item that stays too, with that blocker's history), places,
  former IDs, and every change to them. A capture filed onto one is open again, its
  filing change gone. The group it left is numbered again from 0. Its ref is never
  used again. Nothing undoes it, and it is on no review page.
- Refused, with nothing changed, while an item that stays is merged into one of them,
  replaces one, or names one as its fallback; the refusal names each by ref.
- Reply: `{"dry_run", "outcome", "ref", "title", "under": [{"ref", "title"}]}`; `under`
  lists every item under it, which a dry run shows before anything goes. No `url` or
  `undo_url`.
- The change log, which the export carries: the changes to an erased item are gone, and
  each erased item, every one under it included, gets one change: `record_kind` `item`,
  `record_id` its id, `field` `deleted`, `old_value` its ref, `new_value` null, with the
  agent, why, and source, so `GET /home/version` moves. An item can leave the export's
  `items` with no merge: only its `deleted` change names its id.
- An `agent-write` token lists twenty tools instead of nineteen. A client that checks
  the list for an exact set adds the one.

Before and after v1.20.10, for the agents on this endpoint:

- Before: an agent added a blocker, and only a person could end one, on the Home pages.
- After: `end_blocker` ends one by the two items it links. The end is a `blocker` change
  with the blocker's ref as `old_value` and null as `new_value`, as a person's is, and an
  Undo on the review page brings the blocker back.
- An `agent-write` token lists twenty-one tools instead of twenty. A client that checks
  the list for an exact set adds the one.

Before and after v1.21.1, for the agents on this endpoint:

- Before: only a person could reopen a decided or final decision, on the Home pages.
- After: `reopen_decision` reopens one when an owner asks (Reopening, above). A plain
  write to or from `decided` or `final` stays refused, and the refusal of a move out of
  them names the tool.
- An `agent-write` token lists twenty-three tools instead of twenty-two (v1.21.0 added
  `explain_joint_paybacks`). A client that checks the list for an exact set adds the one.

Status moves are one table for people and agents (`STATUS_MOVES` in
`src/domain/home_tiers.py`). A plain write moves an item among `proposed`, `open`,
`on_hold`, `done`, and `dropped`, and a new item starts `proposed`, `open`, or `on_hold`
(an agent's new item starts `open`). Every other plain move is refused for everyone:
`done` on a decision or option, to or from `decided` or `final` (a choice is recorded
with Choose, or `choose_option`; a decision reopens with
Reopen, or `reopen_decision` when an owner asks, and "Reopen the decision to change its
status", which names that tool, answers any other move out of them), to
`merged` (a merge is `merge_item`), and out of `merged`.

## The read-only copy (v1.17.4)

### `GET /api/ext/v1/home/version` (scope `home:read`)

`{"version": "<id of the newest change>"}`, or `null` before the first change. Answered
from the app's memory: no database query once loaded at boot; it is read from the change
log after each write, so it always names the export's `version`. Compare as text; fetch
the export only when it differs.

### `GET /api/ext/v1/home/export` (scope `home:export`)

The export holds both people's captures and the whole change log, so only the `sync`
role, which acts for no one person, holds its scope. An agent reads items through the
MCP tools and `open-items`.

```json
{"version": "...", "exported_at": "...",
 "items": [...], "parties": [...], "places": [...], "phases": [...],
 "captures": [...], "changes": [...]}
```

Items are sorted by ref, phases by position then name, the rest by id. Every key is always present, `null` when unset.
An item record, in this key order:

`ref` (`W-n`), `former_ids`, `title`, `type`, `status` (stored form: `on_hold`, not "On
hold"), `state`, `flags`, `owner` (`{person_id, name}`, inherited from the item's project
or decision), `parent` (`{ref, name}`), `blocked_by` (`[{ref, name}]`), `places`
(`[{id, name}]`), `doer` and `waiting_on` (`{id, name, person_ids}`), `asked_on`,
`expect_by`, `target`, `firm_due`, `firm_due_set_by` (`{id, name, person_ids}`),
`lead_time_days`, `start`, `finish`, `booked`, `started` (each `{value, source,
confirmed_on}`), `starts_after`, `forecast`, `health`, `undated`, `decide_by`,
`area` (inherited), `area_key` (its own), `shared_with`, `pick`, `decided_by`, `outcome`,
`merged_into` (`{ref, name}`), `phase` (`{id, name}`, a project's), `priority`,
`position`, `notes`, `created_at`.

The OpenAPI document types these as plain strings; the values are:

- `type`: `project`, `task`, `decision`, `option`. `status`: `proposed`, `open`,
  `on_hold`, `done`, `dropped`, `decided`, `final`, `merged`.
- `state` (computed): `proposed`, `on_hold`, `inactive`, `blocked`, `waiting`, `ready`,
  `underway`, `late`, `open`, `decided`, `final`, `not_started`, `done`, `dropped`,
  `merged`. A task is `ready`, `blocked`, `waiting`, `underway`, `late`, or `inactive`
  while it is open, and takes the first of these that is true: `inactive` (behind a
  choice not made), `late` (its firm due passed), `on_hold`, `blocked`, `late` (its
  finish date passed), `waiting`, `underway`, `ready`. So a task whose firm due passed is
  `late` even when it is also on hold, blocked, or waiting, and its `blocked_by`,
  `waiting_on`, and `asked_on` still say what it waits on. A project is `not_started` or
  `underway`; an open decision is `late` once its firm due passed, else `blocked` or
  `open`; an open option is `inactive`; any other item shows its status.
- `flags`, each self-clearing: `firm_due_passed`, `no_news`, `not_confirmed`,
  `waiting_overdue`, `started_unchosen`. `health` (projects): `on_track`, `at_risk`, `late`
  (the project, or a live task or decision under it, is late), `not_known`, else null.
- `priority`: `must`, `should`, `could`, or `wont`.
- `shared_with`: `owners` or `viewers`; `pick`: `one` or `any`; a party's `kind`:
  `person`, `firm`, `agency`, `group`, `agent`, `other`.

`person_ids` names the household people a party stands for: a party with a `person_id`
names that person; a group names its members that are people (Alice and Bob for a group
of both); a firm names none.

A party: `id`, `name`, `kind`, `other_names`, `member_of`, `reach_by`, `referred_by`
(each `{id, name}`), `trade`, `license`, `person_ids`. A place: `id`, `name`,
`other_names`, `part_of` (`{id, name}`), `area_key`. A phase: `id`, `name`, `position`,
`starts_on`, `ends_on`.
A capture: `id`, `person_id`, `text`, `captured_at`, `filed_as` (the item's ref once
filed), `dismissed_reason`.
A change: `id`, `at`, `actor_kind`, `person_id`, `for_person_id`, `token_name`, `role`,
`agent_label` (the label an agent sent with the write, self-declared and not proof of
who wrote; null otherwise), `channel`, `record_kind`, `record_id`, `field`,
`value_read`, `old_value`, `new_value`, `why`, `source`, `state`, `reverses_change_id`,
`ref` (when the record is an item). `actor_kind`, `channel`, and `state` are closed
sets, listed in the OpenAPI document. `record_kind` is what `record_id` names: `item`,
`blocker`, `item_date`, `item_place`, `party`, `place`, `phase`, or `capture`.

Home has no money field and no item whose job is to hold a number. Free text (a
decision's outcome, notes, a change's old and new values) is kept as written and may
quote an amount: that is history, never a source for a figure.

Differences from the sync client's assumed shapes:

- `status` comes in the stored form (`on_hold`, `open`, ...), as every other route sends
  it, not capitalized words.
- A party reference is `{id, name, person_ids}`: parties have ids, not refs.
- Extra keys beyond the assumed ones: `flags`, `blocked_by`, `places`, `firm_due_set_by`,
  `lead_time_days`, `starts_after`, `forecast`, `health`, `undated`, `decide_by`, `area`,
  `area_key`, `pick`, `decided_by`, `outcome`, `merged_into`, `notes`, `created_at`.

## Read API v1 (v1.17.6)

Read-only money routes, each with scope `money:read`, which only a `sync` token
holds. An agent token gets 403 here, and every token gets 401 on
`/api/v1`. Each list is wrapped in an object; there is no pagination.
Money is a decimal string with two places (`"-80.00"`). Ids are UUIDs.

### `GET /api/ext/v1/money/meta` (scope `money:read`)

```json
{"api_version": "1", "app_version": "1.17.11",
 "persons": [{"id": "<uuid>", "name": "Alice"}, {"id": "<uuid>", "name": "Bob"}],
 "accounts": [{"id": "<uuid>", "name": "Chase", "kind": "personal",
               "owner_person_id": "<uuid>", "hand_entered": false},
              {"id": "<uuid>", "name": "Joint Checking", "kind": "joint",
               "owner_person_id": null, "hand_entered": false}]}
```

`kind` is `personal` (one owner) or `joint` (`owner_person_id` null). `hand_entered`
is true for a joint account whose rows were all entered by hand on the Ownership page
(closing costs paid through escrow, for example). Accounts are sorted by name.

### `GET /api/ext/v1/money/transactions?from=YYYY-MM-DD&to=YYYY-MM-DD[&account_id=][&tag=][&tag_prefix=]` (scope `money:read`)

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
  category not yet mapped, except that `group_kind` is `transfer` on a repayment (a joint
  row labelled `repays:<name>`) whatever its category. Only `expense` rows are spending; Settle Up and the budgets
  leave out `transfer` and `income` rows, and rows with `is_settlement` or
  `is_excluded`.
- `payer_person_id` is null on a joint account's row. `depositor_person_id` is set only
  on a joint row (whose deposit it is).
- `shares` is the row's split on every row, whatever its group kind, one entry per
  person, in no fixed order (match on `person_id`): a personal row splits between its payer
  (`payer_percentage`) and the partner; a personal row tagged `joint` (an advance, which
  the joint account should repay) splits 50/50 whatever its `payer_percentage`; a joint deposit with a depositor is the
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

### `GET /api/ext/v1/money/settlements?year=YYYY` (scope `money:read`)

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

### `GET /api/ext/v1/money/balances?year=YYYY` (scope `money:read`)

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
parameters pass. It does not compare enum values: removing or renaming a value passes, so
check each by hand. After an additive change, refresh the snapshot with
`uv run python -m tests.contract.ext_contract`.

## The plan model's push (v1.17.7)

### `PUT /api/ext/v1/money/snapshots` (scope `money:write`, role `sync`)

```json
{"as_of": "2026-12-01",
 "areas": [{"area_key": "yard", "name": "Yard", "budget": "10000.00", "committed": "2500.50",
            "forecast": "10700.00", "spent": null}],
 "lines": [{"line_key": "L1", "area_key": "yard", "label": "Gravel base",
            "item_ref": "W-14", "low": "500", "high": "1000", "basis": "quote",
            "committed": null, "paid": null, "forecast": "800", "payee": null},
           {"line_key": "L3", "area_key": "yard", "label": "Edging", "item_ref": "W-99"}]}
```

One push is one `as_of` for both kinds, stored whole in one transaction; every push is
kept, and a later push for the same date wins on read. Money is a decimal string or
null, finite, under a trillion either way (at most 12 whole digits), with at most two
decimal places: the OpenAPI pattern is `-?\d{1,12}(\.\d{1,2})?`. The app also reads a
JSON number (`100`), an exponent form (`"1E+3"`), and surrounding spaces as the figure
they mean; a client sends the string form. Any figure out of bounds (`NaN`, `Infinity`,
`1E+1000000`, `12.345`) refuses the push with 422 `VALIDATION_ERROR`. A line names
exactly one area, which must be one of the push's areas (a missing, empty, list-valued,
or unknown `area_key` gets 422). `item_ref` is a ref (`W-12`), a former ID, or null; one
that names no item is kept and listed in `unmatched`.

Reply: the stored push, each figure a decimal string with two places (`"500"` comes
back as `"500.00"`).

```json
{"as_of": "2026-12-01", "received_at": "2026-12-12T03:25:55.609155Z",
 "areas": [{"area_key": "yard", "name": "Yard", "budget": "10000.00",
            "committed": "2500.50", "forecast": "10700.00", "spent": null}],
 "lines": [{"line_key": "L1", "area_key": "yard", "item_ref": "W-14",
            "label": "Gravel base", "low": "500.00", "high": "1000.00", "basis": "quote",
            "committed": null, "paid": null, "forecast": "800.00", "payee": null},
           {"line_key": "L3", "area_key": "yard", "item_ref": "W-99", "label": "Edging",
            "low": null, "high": null, "basis": null, "committed": null, "paid": null,
            "forecast": null, "payee": null}],
 "unmatched": ["L3"]}
```

## The daily notice and the morning check (v1.17.8)

Both scopes are the `sync` role's.

### `GET /api/ext/v1/notices[?date=YYYY-MM-DD]` (scope `notices:read`)

```json
{"date": "2026-12-13",
 "notices": [
   {"person_id": "<alice>", "name": "Alice",
    "sections": [
      {"heading": "New since Dec 12",
       "lines": ["Sort the projects into phases · 40 changes by planner",
                 "Paint the gate · Added by writer-t (self-declared: checker)",
                 "Naive thing · Dropped by writer-t (self-declared: checker)",
                 "and 3 more"]},
      {"heading": "Needs you",
       "lines": ["Buy nails · Replace the roof · Due Dec 15",
                 "Buy tar · Replace the roof · Due Dec 16",
                 "Fence · Say yes or no",
                 "and 2 more"]},
      {"heading": "On the Home page",
       "lines": ["4 to decide: Gate latch, Stain colour, Post height, and 1 more",
                 "Agent changes on your items: Sort the projects into phases · 40 changes by planner; and 8 more"]}],
    "reminders": [{"ref": "W-14", "text": "Paint the gate"}]},
   {"person_id": "<bob>", "name": "Bob",
    "sections": [
      {"heading": "New since Dec 12",
       "lines": ["Fence · Proposed by Alice"]},
      {"heading": "Needs you", "lines": ["Fence · Say yes or no"]},
      {"heading": "On the Home page", "lines": ["1 agent change on your items"]}],
    "reminders": []}]}
```

One notice per person, as of the start of `date` in the household's time zone
(`HOUSEHOLD__TIME_ZONE`, an IANA name, default `UTC`); `date` defaults to today there. It
is the person's Needs you, shorter: the rule that picks what needs them is the one the
Home pages' Needs you follows.

`sections`, in this order, empty ones left out:

- `New since <day>`: the person's items that the other person or an agent changed on
  the day before `date`, newest first, each as "<title> · <what> by <who>" (Added,
  Proposed, Marked done, Dropped, Put on hold, Set open, Decided, Confirmed, Merged, or
  Changed). <who> is a person's name, or an agent's token name, followed by "(self-declared:
  <label>)" when the agent sent an `agent_label`. A big agent run is one line in place
  of its items' lines (below). A quiet day has no such section.
- `Needs you`: the To do of the Home pages' Needs you, which the Dashboard's Home card
  also reads (`GET /api/v1/home/summary`):
  the tasks that need the person now, then Proposed items for them to say yes or no to.
  A task needs its owner (its project's owner when it has none of its own) and the
  people its doer stands for when a date of it passed (it is late, or a planned date
  passed unconfirmed), or its start, finish, or firm due is within 14 days, or its
  firm due is within its lead time. A wait due to be chased (past its expect-by, or two
  weeks after it was asked with no expect-by) needs whoever asked, else the owner.
  Other ready or underway work needs no one. Each line is title, project and date, what
  it comes after, its ask ("Waits on <party>, asked <date>"), and its flag, else "Late".
- `On the Home page`: counts, each left out at zero: decisions they can make now, with
  the first three by title ("4 to decide: Gate latch, Stain colour, Post height, and 1
  more"), captures to file, agent changes on their items ("8 agent changes on your
  items"; when a big run is among them, "Agent changes on your items: <run line>; and
  <n> more", naming the newest three big runs, with each run past those and each other
  change counting as one in <n>).
- `Tokens expiring`: "<name>: rotate it on the Settings page".

An agent run is one token's writes with no more than 10 minutes between one and the
next (`RUN_GAP` in `src/domain/home_runs.py`); one `apply_batch` is always one run,
since all its changes carry one time. A run with at least 10 of the writes a line
covers (`FOLD_AT`; a write is one record's changes made together) is big: it reads "<why>
· <n> changes by <token>" when one `why` covers the run, else "<token> made <n>
changes". A person's changes are never in a run, and a smaller run keeps a line per
item. The two lines count different writes, so one run's numbers can differ: `New since`
counts the run's writes of the day before on the person's items; the count line counts
the run's writes the person reviews, of any day (proposals left out; parties, places,
and phases in).

A section shows three lines, then "and n more". A title longer than one line on a phone
is cut at a word with "…". Dates are month names ("Dec 15"; the year only when the date
is more than six months before or after the notice's day, v1.20.2). Lines carry no ref.
A notice with no sections has nothing to send.

`reminders` is the person's phone list: exactly the tasks on their Needs you that they
can tick done (open, and they own it or its doer stands for them), in Needs you's
order, each with its `ref`, never null. Nothing else is on it: decisions are named in
the `On the Home page` section. A task one person owns and the other does is on both
lists. A wait that needs the person who asked, when they neither own nor do the task, is
in their Needs you but not on their list. Tick or untick a reminder by its ref (below).
An item that leaves the list no longer needs that person.

What the sync job changes:

- Send `sections` as they come; drop any handling of the old headings (Firm dues, To
  decide, Yours to do or mark done, Proposed: yes or no, Captured, to file, Held for
  you, Waiting on others).
- Build each person's phone list from their `reminders`, keyed by `ref`, instead of its
  own rule (a doer who is a person); take due date, notes, and link from the export by
  ref as before. No reminder has a null ref.

Before and after v1.19.2, for the sync job (frigg) and any other reader of the notice:
the reply's shape is unchanged; only line text changes. A big agent run, which before
was one line per item ("…and 200 more"), is now one line in `New since <day>`, and the
count "240 agent changes on your items" becomes "Agent changes on your items: <run
line>; and <n> more" when a big run is among them. A client that matched the count line
by its number and words matches "agent change" in it, ignoring case, instead. The first view
(`GET /api/v1/home`, gone since v1.20.2) gained `agent_line`, the same line, beside
`agent_changes`, which still counts every write.

### `POST /api/ext/v1/notices/items/{ref}/done` and `/undone` (scope `notices:reply`)

Body `{"person_id", "event_id", "at"}`, all required. Reply `{"ref", "status"}` with
`status` the item's status after the call (v1.19.0; before, the reply also had `state`):

```json
{"ref": "W-3", "status": "done"}
```

Idempotent on `event_id`: a retried send gets the same reply and lands once; an
`event_id` already used by another kind of event (a capture, a tick, an untick) is
refused with 422. A tick marks a task or project done, never a decision (422): a decision
settles with a choice, on the Home page or through `choose_option`. A tick marks the item done as that person with channel
`notice`; an untick reopens an item that is still done, to the status it had before
that person's tick (else before its newest Done), and changes nothing when the item is
not done. A person who neither owns nor
does the item gets 403; an unknown ref 404; a rule refusal (open work under it) 422.
Changes are stamped when they land; `at` (the phone's time) is kept with the event.

### `POST /api/ext/v1/notices/captures` (scope `notices:reply`)

Body `{"person_id", "event_id", "text", "at"}`, all required. Reply `{"id"}`.
Idempotent on `event_id`. A `person_id` that is no household person answers 409
`CONFLICT`. The Home pages call the list of captures "Inbox" (its path stays
`/home/captures`). The capture waits in the Inbox until it is filed (onto an
item or as a new one, by either person on the Home page or by an agent acting for that
person through `file_capture`) or dismissed with a reason; it is in the export's
`captures`, with `filed_as` (a ref) once filed. There is no ext route to file one: the
sync job only sends captures.

### `GET /api/ext/v1/home/open-items` (scope `home:read`)

`{"items": [...]}`: every item that is open, on hold, or decided, each as the export
records it (doer, waiting on, asked on, booked date, firm due, and `flags`, where
`no_news` marks underway work with no change for 14 days). An `agent-read` or
`agent-write` token reads it; an `agent-write` token writes what it finds through the
MCP endpoint.
