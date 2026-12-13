# The ext API: the contract for jobs and agents

Routes under `/api/ext/v1` take a service token only (`Authorization: Bearer cfns_...`);
a session cookie never authenticates here, and a token never authenticates `/api/v1`.
Each route declares the scope it needs; a route that declares none refuses every token.
This release changes the contract before its first release; from the first release on, a
change within v1 is additive. Money is a decimal string. Dates are `YYYY-MM-DD`; a time is
ISO 8601, and a client sends one with an offset (a capture's time sent without one is
accepted and read back without one).

Errors are `{"error": {"code", "message"}}`:

| Status | `code` | When |
|---|---|---|
| 401 | `AUTHENTICATION_ERROR` | A missing, unknown, expired, revoked, or rotated-away token (a rotated token works for its overlap, below) |
| 403 | `FORBIDDEN` | A token without the route's scope; a tick by a person who neither owns nor does the item |
| 404 | `NOT_FOUND` | A ref that names no item |
| 409 | `TRACKER_CLOSED` | A tracker write while the tracker is closed |
| 409 | `TRACKER_OPEN` | An import while the tracker is open |
| 409 | `CONFLICT` | A write that breaks a stored record, such as a capture for a `person_id` that is no person |
| 422 | `VALIDATION_ERROR` | A refused request or row, or a body or parameter that fails its schema; the message names each failing field by path (`items.0.title: Field required`) |
| 422 | `LOOP`, `CONSTRAINT` | A link that would close a loop; a record that breaks a stored rule |
| 500 | `INTERNAL_ERROR` | A fault in the app |

The browser API answers a failed schema the same way. The OpenAPI document
(`/api/openapi.json`) declares only the 200 and 422 responses of each route, and its
`info.version` is not the app's version (`/meta` gives that); the other statuses are
listed here. It is the final word on each field's name, type, and requiredness.

Clients call the canonical host, `https://couplefins.com`; any other host answers 308,
and a client may drop the header when it follows a redirect to another host.

A token near expiry gets `Couplefins-Token-Expires: YYYY-MM-DD` on each response: within
14 days of expiry, or in the last half of its life when that is shorter (a 7-day importer
token gets it from day 4). The header is absent otherwise. A token made without an expiry
lives 90 days; the longest is a year.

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

One batch, applied whole or not at all, and only while the tracker is closed: once it is
open the import answers 409 `TRACKER_OPEN`. Every record carries a `key` the importer
keeps stable (an old row ID). Records name each other by key, never by app id or ref, and
a key from an earlier batch resolves. A record whose key the app already holds counts as
unchanged and adds nothing, so a batch sent twice adds nothing the second time.

```json
{
  "parties": [{"key": "CT-1", "name": "A roofer", "kind": "firm",
               "other_names": [], "member_of": null, "reach_by": null, "referred_by": null,
               "trade": null, "license": null, "person_id": null}],
  "places":  [{"key": "room:kitchen", "name": "Kitchen", "other_names": [],
               "part_of": null, "area_key": null}],
  "items": [{"key": "job:roof", "type": "project", "title": "Replace the roof",
             "status": "open", "owner_person_id": "<uuid>"},
            {"key": "DC-12", "type": "decision", "title": "Pick a shingle",
             "status": "On hold", "parent": "job:roof", "former_ids": ["DC-12", "DC-15"],
             "owner_person_id": "<uuid>", "doer": "CT-1", "waiting_on": null,
             "asked_on": null, "expect_by": null, "target": null, "firm_due": null,
             "firm_due_set_by": null, "miss_cost": null, "lead_time_days": null,
             "area_key": null, "shared_with": null, "notes": "", "pick": "one",
             "decided_by": null, "outcome": null, "fallback": null, "replaces": null,
             "merged_into": null, "places": ["room:kitchen"],
             "dates": [{"kind": "start", "value": "2027-01-05", "source": "quote of Nov 3",
                        "confirmed_on": null}]},
            {"key": "AC-104", "type": "task", "title": "Order the underlayment",
             "status": "open", "parent": "job:roof", "former_ids": ["AC-104"]}],
  "links":   [{"item": "AC-104", "blocker": "DC-12", "key": null}],
  "changes": [{"item": "DC-12", "at": "2026-11-01", "field": "outcome",
               "old_value": null, "new_value": "Charcoal", "why": "Recorded in the old tracker",
               "source": "old tracker row DC-12", "key": null}]
}
```

- Every list is optional, and a key the request does not name is ignored (a misspelled
  list imports nothing and answers 200). Required fields: a party `key`, `name`, `kind`;
  a place `key`, `name`; an item `key`, `type`, `title`, `status`; a link `item`,
  `blocker`; a change `item`, `at`, `field`, `why`; a date `kind`, `value` (null
  allowed). Other fields default as shown.
- `type`: `project`, `task`, `decision`, `option`. `status`: `proposed`, `open`,
  `on_hold`, `done`, `dropped`, `decided`, `final`, `merged`, written either way ("On
  hold" or `on_hold`): the OpenAPI document lists the stored forms only. Party `kind`:
  `person`, `firm`, `agency`, `group`, `agent`, `other`. Date `kind`: `start`, `finish`,
  `booked`, `started`. `shared_with`: `owners` or `viewers`. `pick`: `one` or `any`.
- A decision's `pick` defaults to `one`. Owners go on projects and decisions only, and an
  open project or decision needs its own owner (`Item DC-12: An open decision needs an
  owner`, even under an owned project).
- `decided_by` is who may settle a decision: null (either person alone), `both`, or a
  person's id; anything else, or a decider on anything but a decision, is refused, here
  and on every other write. `not_recorded` marks a decided or final decision whose decider
  the old record does not name; only the import sets it, and the app treats the decision
  as settled. The Work pages and the agent tools refuse it.
- A link's key defaults to `<item>><blocker>`; a change's to a digest of its content.
  A change's `at` is a date (midnight UTC) or a time (no offset is UTC); it is kept in
  the log in UTC. Every imported change is recorded as the import's.
- Refused with 422, as a single write refuses them: a new item's former ID already in use
  or one that reads as a ref (`W-1`, `12`), two records with one key, a key that names
  nothing, an option not under a decision, open work under a merged item, an item merged
  into itself, a party or place inside itself, two dates of one kind on an item, a change
  whose `why` is blank, a decided decision with no chosen option or outcome, `decided_by`
  `not_recorded` on anything but a decided or final decision, and a batch that would
  close a loop. A refused batch adds nothing.

Reply:

```json
{"added":     {"items": 3, "links": 1, "parties": 1, "places": 1, "changes": 1},
 "unchanged": {"items": 0, "links": 0, "parties": 0, "places": 0, "changes": 0},
 "refs": {"job:roof": "W-1", "DC-12": "W-2", "AC-104": "W-3"}}
```

`refs` names every item in the batch, new or not. Refs are unique, not consecutive: a
refused batch, or a dry run, that drew refs leaves a gap.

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
 "counts": {"project": {"open": 1}, "decision": {"on_hold": 1}, "task": {"open": 1}},
 "links": [{"item": "W-3", "blocker": "W-2"}],
 "loops": [],
 "unplaced": [],
 "unowned": [],
 "former_ids": {"AC-104": "W-3", "DC-12": "W-2", "DC-15": "W-2"}}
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

A person's own Claude app (claude.ai on the web, desktop, and mobile) reaches the endpoint
as a custom connector, with an agent-write token that acts for that person entered as its
API key and sent as Authorization: Bearer. A connector's header can't be changed once
added, so a rotation means adding the connector again within the overlap. Each tool's
description carries the conventions an agent with no other rules needs: name items by
title to a person, say a change before writing it, give the source as who, where, and
when, put no amount in a title or field, and report each field's outcome.

| Tool | Scope | Does |
|---|---|---|
| `search_work` | `tracker:read` | `{query, type, state, open_only}`, all optional (`open_only` defaults true): items with their computed state, filtered by text in the title or notes, type, state |
| `get_work_item` | `tracker:read` | `{item}`: one item in full, with dates, blockers, places, children, history |
| `list_captures` | `tracker:read` | No input: the open captures of the person the token acts for: `{captures: [{id, text, captured_at}]}` |
| `update_work_item` | `tracker:write` | `{item, changes, expect, why, source, agent_label, dry_run}`; every field applies at once, or a rule broken refuses the call |
| `add_work_item` | `tracker:write` | `{type, title, parent, fields, why, source, agent_label, dry_run}`; the item lands open |
| `set_work_date` | `tracker:write` | `{item, kind, value, expect, why, source, agent_label, dry_run}`; applies at once |
| `choose_work_option` | `tracker:write` | `{decision, options, outcome, why, source, agent_label, dry_run}`; records a decision's choice as the token's person; applies at once (v1.19.0) |
| `add_work_blocker` | `tracker:write` | `{item, blocker, why, source, agent_label, dry_run}` |
| `file_capture` | `tracker:write` | `{capture, item, type, title, parent, why, agent_label, dry_run}`; files one capture onto an item or as a new item, which lands open |
| `set_work_party` | `tracker:write` | `{party, name, kind, other_names, member_of, trade, license, reach_by, referred_by, person_id, why, source, agent_label, dry_run}`; adds a party (no `party`) or changes the one named; applies at once (v1.18.0; the last five v1.19.0) |
| `set_work_place` | `tracker:write` | `{place, name, other_names, part_of, area_key, why, source, agent_label, dry_run}`; adds a place (no `place`) or changes the one named; applies at once (v1.18.0; `area_key` v1.19.0) |
| `add_work_place` | `tracker:write` | `{item, place, why, source, agent_label, dry_run}`; puts the item at the place; applies at once (v1.18.0) |
| `end_work_place` | `tracker:write` | `{item, place, why, source, agent_label, dry_run}`; ends the item at the place; applies at once (v1.18.0) |
| `list_work_phases` | `tracker:read` | No input: the phases in order, `{phases: [{id, name, position, starts_on, ends_on}]}` (v1.19.0) |
| `set_work_phase` | `tracker:write` | `{phase, name, position, starts_on, ends_on, why, source, agent_label, dry_run}`; adds a phase (no `phase`) or changes the one named; applies at once (v1.19.0) |
| `move_work_item` | `tracker:write` | `{item, type, parent, why, source, agent_label, dry_run}`; a new parent or type, the ref and status kept; applies at once (v1.19.0) |
| `apply_work_batch` | `tracker:write` | `{changes, why, source, agent_label, dry_run}`; phases, moves, merges, and items' phase, priority, and position, all kept or none (v1.19.0) |

A token sees only the tools its scopes allow: `agent-read` the four read tools,
`agent-write` all seventeen. A write tool called with an `agent-read` token answers
`FORBIDDEN` and writes nothing; an unknown tool answers `NOT_FOUND`.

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
`add_work_item` refuses a field given both beside `fields` and in it (`title` beside
`fields.title`; `fields.status` too). `fields` and `changes`
take these fields: `title`, `status`, `owner_person_id`, `doer_party_id`,
`waiting_on_party_id`, `asked_on`, `expect_by`, `target`, `firm_due`,
`firm_due_set_by_party_id`, `miss_cost`, `lead_time_days`, `area_key`, `shared_with`,
`notes`, `pick`, `decided_by`, `outcome`, `fallback_option_id`, `replaces_id`, `phase_id`,
`priority`, `position`. A type or a parent moves with `move_work_item`; a merge is not a
field here, and any other name is refused as unknown.

`agent_label` is optional: a short name the agent gives itself, 1 to 40 letters, digits,
spaces, dots, dashes, or underscores, starting with a letter or digit (trimmed; empty
counts as none). Any other value refuses the call, which writes nothing. Each change the
call records keeps it beside the token's name and role, and the history, the review of
agent changes, and the export show it. It is self-declared: the app does not check it,
so it tells apart agents that share one token and proves nothing about who wrote. The
token's name is the only identity the app vouches for.

Replies are one JSON object in the result's text:

- `search_work`: `{"count", "items": [{"ref", "type", "title", "status", "state",
  "flags", "parent", "owner", "target", "firm_due", "former_ids", "phase", "priority",
  "position"}], "truncated"}`; at most 60 items, `truncated` true when there are more.
  `phase` is the project's phase by name, or null.
- `get_work_item`: the search item's keys, with `notes`, `health`, `decide_by`, `dates`
  (`{kind: {value, source}}`), `blocked_by`, `under`, `places`, and `history` (the 20
  newest changes, each `{at, field, old, new, why, by}`).
- `update_work_item`: `{"ref", "dry_run", "fields": [{"field", "outcome", "old",
  "new"}]}`, where `outcome` is `applied`, or `would apply` on a dry run.
- `add_work_item`: `{"dry_run": false, "ref", "status"}`; on a dry run
  `{"dry_run": true, "would_create", "status"}` with the type and the status it would
  land at.
- `set_work_date`: `{"dry_run", "kind", "outcome", "old", "new"}`, `outcome` `applied`
  (`would apply` on a dry run).
- `choose_work_option`: `{"dry_run", "outcome", "ref", "status"}`, `status` the
  decision's after the choice (`final`), `outcome` `applied` (`would
  apply` on a dry run).
- `add_work_blocker`: `{"dry_run": false, "linked": true}`, or `{"dry_run": true,
  "would_link": true}`; a link that exists answers `linked` and adds nothing.
- `file_capture`: below.
- `set_work_party`: `{"dry_run", "added", "party": {"id", "name", "other_names", "kind",
  "trade", "license", "person_id", "member_of", "reach_by", "referred_by"}}`, each of
  the last three `{id, name}` or null; `set_work_place`: `{"dry_run", "added", "place":
  {"id", "name", "other_names", "area_key", "part_of"}}`. `added` is true when the call
  adds the record; `id` is null on a dry run that adds one.
- `add_work_place`: `{"dry_run": false, "ref", "place": {"id", "name"}, "placed": true}`,
  or `"would_place": true` on a dry run; an item already at the place answers `placed` and
  adds nothing. `end_work_place`: the same with `"ended": true` or `"would_end": true`;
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
Work page's forms do; `area_key` is a key of the outside plan model's areas and is not
checked against them. `person_id` links the party to a person of the household (an id
from `get_work_item`'s owner or the export), so a task the party does reaches that
person's list; one that is no person answers `NOT_FOUND`, and one another party
already is answers `VALIDATION_ERROR` with that party's id. A name or other name another
record of its kind already holds is refused with that record's id (`A party named Oak
Fence Co exists (<id>): change that one`), so a check that runs twice adds one record.
A place or a group inside itself is refused. Each changed field is recorded on the party
or place with the agent, its label, the why, and the source; an item's place is recorded
on the item (field `place`), as `get_work_item`'s history shows. These changes, like
blockers, are not on the review page and are not undone there: to take one back, an
agent sets the old value again, which the change log keeps.

`file_capture` files one open capture of the person the token acts for, in one write:
onto an existing item (`item`, a ref or former ID), or as a new item (`type`, `title`,
and `parent` but for a project); give one or the other. A new item lands open; a new
project or decision belongs to the capture's person. It
takes no `source`: the capture is the source of every change it records, as "Captured
on the daily notice, YYYY-MM-DD". It records the capture's words on the item (field
`capture`, with the capture's id as `value_read`) and the item on the capture (field
`filed_as`), and the capture leaves `list_captures` and the person's first view. It
answers `{"dry_run", "capture", "ref", "new", "status"}`; on a dry run for a new item
`ref` is null and `status` is the one it would land at. Filing onto an item changes none
of its fields. A capture already filed or dismissed, or another person's, is refused.
Only a person dismisses a capture, on the Work page, where either person files or
dismisses either person's captures; the agent tools are unchanged by that.

Every agent write applies at once (v1.19.0), on any item, whoever owns it, from either
person's token, or is refused when it breaks a rule. Nothing waits for a person's yes.
Each change is in the change log with the agent, its label, the why, and the source,
and an agent's write to an item undoes in one step on the review page of the item's
owner, or of its owner before the write when the write moved it or changed its owner.

- A new item lands open. A new project or decision with no `owner_person_id` in
  `fields` is owned by the person the token acts for.
- `expect` is the value the agent read. A field or date whose value changed since
  applies anyway, as a person's write does, and the change keeps the value read beside
  the value it replaced.
- Refused, and nothing kept: a status move the tracker never makes (below), a rule
  broken (an owner on a task, a decider on a task, an open task with no project above
  it, a loop, open work under a done item), and `decided_by` `not_recorded` (only the
  import sets it).

Choosing (v1.19.0). `choose_work_option` records a decision's choice, as the Work page's
"Record a choice" does, for the person the token acts for, who asked for it: the options
named in `options` (refs) are decided, the others and their open, on-hold, or Proposed
work are dropped, and the decision lands `final` whatever its `decided_by` says, so no
one is asked to confirm it. A pick-one decision takes one option; a decision with no options takes
`outcome` in words. Refused: a decision not open or on hold (reopen it first on the
Work page), an option not the decision's, no option for a decision that has some, two
for a pick-one decision. The decision's owner undoes it on the review page, which
reopens the decision as Reopen does.

Phases and order (v1.19.0). A phase is a stage of the household's work: a name, a
`position` (its place in the order, 0 or more), and an optional `starts_on` and
`ends_on` (an end before the start is refused). A project names
its phase (`phase_id`) and its `priority` within it: `must`, `should`, `could`, or
`wont`. An item under another has a `position`, its place among the items under the same
parent (0 or more; ties are allowed). Only a project has a phase and a priority, and only
an item under another has a position; any other is refused (`Only a project has a phase
and a priority`). Each applies at once through `update_work_item`.

- `set_work_phase` adds a phase with `name` and `position` (and `starts_on`,
  `ends_on`), or changes the one `phase` names, by id or name as parties and places are
  named, setting only the fields given (`starts_on` or `ends_on` null clears it). A name
  another phase holds is refused with its id. A phase is never removed. Reply:
  `{"dry_run", "added", "phase": {"id", "name", "position", "starts_on", "ends_on"}}`,
  `id` null on a dry run that adds one.
- `move_work_item` gives an item a new `type` and `parent` (a ref; none for a project),
  as the Work pages' move does; the ref and the status stay. What no longer fits is
  cleared, each as a recorded change: an owner off anything but a project or decision, a
  position off an item that leaves its parent or becomes a project, and a phase and
  priority off anything but a project. It applies at once, whoever owns the item or the
  new parent. A step made a project or decision keeps its owner, else the token's person
  owns it. A done item never becomes a decision or option. Reply: `{"dry_run",
  "outcome", "ref", "type", "status", "parent", "was": {"type", "parent"}, "cleared":
  {field: old value}}`, `outcome` `applied` (`would apply` on a dry run).
- `apply_work_batch` takes `changes`, 1 to 500, each with a `kind`:
  `set_work_phase` (as that tool, without why and the rest), `move_work_item` (`item`,
  `type`, `parent`), `merge_work_item` (`item` closes Merged into `into`, which stays),
  or `update_work_item` with `item` and only `phase` (a phase's id or name; null takes
  the project out), `priority`, or `position`. Any other kind or field is refused before
  anything runs. Each change applies at once. A merge needs everything under the merged
  item closed and the kept item open; the kept item takes the merged item's ref and
  former IDs as its own former IDs; a merged item is never merged again.
  The changes run in order in one transaction, so a later change can name a phase an
  earlier one added; every one is kept, or the first refusal keeps nothing and names it
  by index (`changes.3: No item W-999`). Reply: `{"dry_run", "count", "changes":
  [...]}`, one result per change in order, each with `kind` and `outcome` (`applied`,
  or `would apply` on a dry run) and the reply of its tool: `added` and `phase`; `ref`
  and `fields` (`[{field, old, new}]`, `new` null on a dry run for a phase the same dry
  run adds); `ref`, `type`, `status`, `parent`, `was`, and `cleared`; or `ref` and
  `into`. A position is 0 to 2147483647.
- Undo: each item's part of a batch, and each move, undoes on its owner's review page
  like any agent write; a move undoes by moving back, with what it cleared, and keeps a
  position set since. A merge undoes from the merged item's entry (an undo of the kept
  item's write leaves the merged IDs with it): the merged item goes back to the status
  it had, merged into nothing, and the former IDs the merge moved go back to it; the
  undo is refused when one of them moved again (the kept item merged on since). A
  phase's change is not undone there, as with parties and places. To take back a whole
  batch, send another batch with the old values, which the first batch's reply (or its
  dry run) gives.

Before and after v1.18.0, for the authors of agents on this endpoint (none calls the new
tools today):

- Before: an agent could set `doer_party_id` or `waiting_on_party_id` only to a party a
  person had added, read its id from `open-items`, and could not add or change a party
  or a place, or put an item at a place.
- After: four new tools, above. Every tool that existed keeps its inputs, replies, and
  tiers. An `agent-write` token lists twelve tools instead of eight; a
  client that checks the list for an exact set adds the four. `set_work_party` answers
  the party's id, which `doer_party_id` and `waiting_on_party_id` take.
- To record a contractor a message names: `set_work_party` with `name`, `kind`, and the
  message as `source` (a dry run first, as for any write); a refusal that the name is in
  use gives the existing party's id. To put work at a place: `set_work_place` if the
  place is new, then `add_work_place`.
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
  - `update_work_item`: title, owner, target, area, sharing, notes, a decision's
    settings, `status` `dropped`, and a stale `expect` now apply. An agent makes every
    status move a person makes: it reopens done or dropped work, answers a Proposed item
    (`open` or `dropped`), and starts a new item on hold. Each field's reply has no
    `reason` key, and `outcome` is only `applied` or `would apply`: `held`, `would
    hold`, and `refused` are gone (a refusal is an error for the whole call).
  - `add_work_item`: the `proposed` argument is gone and refused as unknown; every new
    item lands open, and a new project or decision is owned by the owner given, else
    the token's person.
  - `set_work_date`: a stale date applies; `outcome` is never `held`.
  - `file_capture`: a new item lands open.
  - `set_work_party` takes `trade`, `license`, `reach_by`, `referred_by`, and
    `person_id`; `set_work_place` takes `area_key`. Their replies add those fields.
  - Five new tools: `list_work_phases`, `set_work_phase`, `move_work_item`,
    `apply_work_batch` (which also merges), and `choose_work_option`, which records a
    decision's choice (refused to agents before). `update_work_item` and
    `add_work_item` take `phase_id`, `priority`, and `position`. `search_work` and
    `get_work_item` answer `phase`, `priority`, and `position`, and the export adds the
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
- To load phases and put the work in order: `list_work_phases` and `search_work` to read
  what is there, then one `apply_work_batch` with the phases first, then the moves and
  merges, then each project's phase and priority and each step's position, as a dry run
  first.

Status moves are one table for people and agents (`STATUS_MOVES` in
`src/domain/work_tiers.py`). A plain write moves an item among `proposed`, `open`,
`on_hold`, `done`, and `dropped`, and a new item starts `proposed`, `open`, or `on_hold`
(an agent's new item starts `open`). Every other plain move is refused for everyone:
`done` on a decision or option, to or from `decided` or `final` (a choice is recorded
with Choose, or `choose_work_option`; a person reopens a decision with Reopen, and
"Reopen the decision to change its status" answers any other move out of them), to
`merged` (a merge is `merge_work_item`), and out of `merged`.

## The read-only copy (v1.17.4)

### `GET /api/ext/v1/tracker/version` (scope `tracker:read`)

`{"version": "<id of the newest change>"}`, or `null` before the first change. Answered
from the app's memory: no database query once loaded at boot; it is read from the change
log after each write, so it always names the export's `version`. Compare as text; fetch
the export only when it differs.

### `GET /api/ext/v1/tracker/export` (scope `tracker:export`)

The export holds both people's captures and the whole change log, so only the `sync` and
`importer` roles, which act for no one person, hold its scope. An agent reads items
through the MCP tools and `open-items`.

```json
{"version": "...", "exported_at": "...",
 "items": [...], "parties": [...], "places": [...], "phases": [...],
 "priority_lists": [...],
 "captures": [...], "changes": [...]}
```

Items are sorted by ref, phases by position then name, the rest by id. Every key is always present, `null` when unset.
An item record, in this key order:

`ref` (`W-n`), `former_ids`, `title`, `type`, `status` (stored form: `on_hold`, not "On
hold"), `state`, `flags`, `owner` (`{person_id, name}`, inherited from the item's project
or decision), `parent` (`{ref, name}`), `blocked_by` (`[{ref, name}]`), `places`
(`[{id, name}]`), `doer` and `waiting_on` (`{id, name, person_ids}`), `asked_on`,
`expect_by`, `target`, `firm_due`, `firm_due_set_by` (`{id, name, person_ids}`),
`miss_cost`, `lead_time_days`, `start`, `finish`, `booked`, `started` (each `{value,
source, confirmed_on}`), `starts_after`, `forecast`, `health`, `undated`, `decide_by`,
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
  `waiting_overdue`, `started_unchosen`. `health` (projects): `on_track`, `at_risk`, `late`, `not_known`,
  else null.
- `priority`: `must`, `should`, `could`, or `wont`.
- `shared_with`: `owners` or `viewers`; `pick`: `one` or `any`; a party's `kind`:
  `person`, `firm`, `agency`, `group`, `agent`, `other`.

`person_ids` names the household people a party stands for: a party with a `person_id`
names that person; a group names its members that are people (Alice and Bob for a group
of both); a firm names none.

A party: `id`, `name`, `kind`, `other_names`, `member_of`, `reach_by`, `referred_by`
(each `{id, name}`), `trade`, `license`, `person_ids`. A place: `id`, `name`,
`other_names`, `part_of` (`{id, name}`), `area_key`. A phase: `id`, `name`, `position`,
`date`. A priority list: `id`, `writer`
(`{person_id, name}`), `written_at`, `steps` (`[{position, text, items: [{ref, name}]}]`).
A capture: `id`, `person_id`, `text`, `captured_at`, `filed_as` (the item's ref once
filed), `dismissed_reason`.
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
{"api_version": "1", "app_version": "1.17.11",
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
  person, in no fixed order (match on `person_id`): a personal row splits between its payer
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
parameters pass. It does not compare enum values: removing or renaming a value passes, so
check each by hand. After an additive change, refresh the snapshot with
`uv run python -m tests.contract.ext_contract`.

## The plan model's push (v1.17.7)

### `PUT /api/ext/v1/money/snapshots` (scope `snapshots:write`, role `sync`)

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
that names no item is kept and listed in `unmatched`. The push is outside the "tracker
closed" switch.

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

### `GET /api/ext/v1/tracker/notices[?date=YYYY-MM-DD]` (scope `notices:read`)

```json
{"date": "2026-12-13",
 "notices": [
   {"person_id": "<alice>", "name": "Alice",
    "sections": [
      {"heading": "New since Dec 12",
       "lines": ["Paint the gate · Added by writer-t (self-declared: checker)",
                 "Naive thing · Dropped by writer-t (self-declared: checker)",
                 "Buy flashing · Put on hold by writer-t (self-declared: checker)",
                 "and 3 more"]},
      {"heading": "Needs you",
       "lines": ["Buy nails · Replace the roof · Due Dec 15",
                 "Buy tar · Replace the roof · Due Dec 16",
                 "Fence · Say yes or no",
                 "and 2 more"]},
      {"heading": "On the Work page",
       "lines": ["4 to decide: Gate latch, Stain colour, Post height, and 1 more",
                 "8 agent changes on your items"]}],
    "reminders": [{"ref": "W-14", "text": "Paint the gate"}]},
   {"person_id": "<bob>", "name": "Bob",
    "sections": [
      {"heading": "New since Dec 12",
       "lines": ["Fence · Proposed by Alice"]},
      {"heading": "Needs you", "lines": ["Fence · Say yes or no"]},
      {"heading": "On the Work page", "lines": ["1 agent change on your items"]}],
    "reminders": []}]}
```

One notice per person, as of the start of `date` in the household's time zone
(`HOUSEHOLD__TIME_ZONE`, an IANA name, default `UTC`); `date` defaults to today there. It
is the person's first view, shorter: the same rule picks what needs them, in the same
words.

`sections`, in this order, empty ones left out:

- `New since <day>`: the person's items that the other person or an agent changed on
  the day before `date`, newest first, each as "<title> · <what> by <who>" (Added,
  Proposed, Marked done, Dropped, Put on hold, Set open, Decided, Confirmed, Merged, or
  Changed). <who> is a person's name, or an agent's token name, followed by "(self-declared:
  <label>)" when the agent sent an `agent_label`. A quiet day has no such section.
- `Needs you`: the first view's Needs you, which the Work page's Home count also reads:
  the tasks that need the person now, then Proposed items for them to say yes or no to.
  A task needs its owner (its project's owner when it has none of its own) and the
  people its doer stands for when a date of it passed (it is late, or a planned date
  passed unconfirmed), or its start, finish, or firm due is within 14 days, or its
  firm due is within its lead time. A wait due to be chased (past its expect-by, or two
  weeks after it was asked with no expect-by) needs whoever asked, else the owner.
  Other ready or underway work needs no one. Each line is title, project and date, what
  it comes after, its ask ("Waits on <party>, asked <date>"), and its flag, else "Late".
- `On the Work page`: counts, each left out at zero: decisions they can make now, with
  the first three by title ("4 to decide: Gate latch, Stain colour, Post height, and 1
  more"), captures to file, agent changes on their items.
- `Tokens expiring`: "<name>: rotate it on the Settings page".

A section shows three lines, then "and n more". A title longer than one line on a phone
is cut at a word with "…". Dates are month names ("Dec 15"; the year only when it is not
the notice's year). Lines carry no ref. A notice with no sections has nothing to send.

`reminders` is the person's phone list: exactly the tasks on their Needs you that they
can tick done (open, and they own it or its doer stands for them), in Needs you's
order, each with its `ref`, never null. Nothing else is on it: decisions are named in
the `On the Work page` section. A task one person owns and the other does is on both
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

### `POST /api/ext/v1/tracker/items/{ref}/done` and `/undone` (scope `notices:reply`)

Body `{"person_id", "event_id", "at"}`, all required. Reply `{"ref", "status"}` with
`status` the item's status after the call (v1.19.0; before, the reply also had `state`):

```json
{"ref": "W-3", "status": "done"}
```

Idempotent on `event_id`: a retried send gets the same reply and lands once; an
`event_id` already used by another kind of event (a capture, a tick, an untick) is
refused with 422. A tick marks a task or project done, never a decision (422): a decision
settles with a choice, on the Work page or through `choose_work_option`. A tick marks the item done as that person with channel
`notice`; an untick reopens an item that is still done, to the status it had before
that person's tick (else before its newest Done), and changes nothing when the item is
not done. A person who neither owns nor
does the item gets 403; an unknown ref 404; a rule refusal (open work under it) 422.
Changes are stamped when they land; `at` (the phone's time) is kept with the event.

### `POST /api/ext/v1/tracker/captures` (scope `notices:reply`)

Body `{"person_id", "event_id", "text", "at"}`, all required. Reply `{"id"}`.
Idempotent on `event_id`. A `person_id` that is no household person answers 409
`CONFLICT`. The capture waits on that person's first view until it is filed (onto an
item or as a new one, by either person on the Work page or by an agent acting for that
person through `file_capture`) or dismissed with a reason; it is in the export's
`captures`, with `filed_as` (a ref) once filed. There is no ext route to file one: the
sync job only sends captures.

### `GET /api/ext/v1/tracker/open-items` (scope `tracker:read`)

`{"items": [...]}`: every item that is open, on hold, or decided, each as the export
records it (doer, waiting on, asked on, booked date, firm due, and `flags`, where
`no_news` marks underway work with no change for 14 days). An `agent-read` or
`agent-write` token reads it; an `agent-write` token writes what it finds through the
MCP endpoint.
