# Running and deploying Couplefins

The app is one container: FastAPI serves both the API and the built frontend
from the same origin, backed by Neon PostgreSQL.

- **Production**: <https://couplefins.com>. `www.couplefins.com` and
  `couplefins.fly.dev` redirect there.
- **Domain**: registered and DNS hosted at Squarespace. `@` has A/AAAA records
  for the app's Fly IPs, `www` is a CNAME to `couplefins.fly.dev`, and Fly
  holds a certificate for each name (`fly certs list`).
- **Platform**: Fly.io, one machine in `sjc`
- **Database**: Neon, `us-west-2` (unchanged by hosting — the same database the
  laptops already used)

## Local development

Unchanged. `pnpm dev` runs the API on :8001 and Vite on :5174, with Vite
proxying `/api` to the API. Nothing about hosting affects this loop: the static
mount is a no-op when `web/dist` does not exist.

## First-time Fly setup

```bash
fly auth login
fly launch --no-deploy --name couplefins --region sjc   # keeps the committed fly.toml
```

Set the secrets **before the first deploy**. `AUTH__JWT_SECRET` has a
development default that is long enough to pass validation, so an app deployed
without this would happily sign sessions with a value that is in the public
repository:

```bash
fly secrets set \
  DATABASE__URL='postgresql+asyncpg://USER:PASS@ep-xxxx-pooler.us-west-2.aws.neon.tech/DB?sslmode=require' \
  AUTH__JWT_SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"

# Optional. Without it, chat is unavailable and nothing else changes.
fly secrets set CHAT__ANTHROPIC_API_KEY='sk-ant-...'
```

### Sign in with Apple (optional)

Without these five secrets the login page offers passwords only. With them it
also offers "Sign in with Apple", and each person can link their Apple ID on the
Account page. An Apple ID that nobody has linked cannot log in.

In the Apple Developer portal (Certificates, Identifiers & Profiles):

- an App ID with Sign in with Apple enabled as a primary App ID;
- a Services ID (the client ID) grouped under it, with domain `couplefins.com`
  and return URL `https://couplefins.com/api/v1/auth/apple/callback`;
- a key with Sign in with Apple enabled. Apple lets you download the `.p8` once:
  keep a copy in the password manager, then delete the download.

```bash
fly secrets set \
  APPLE__TEAM_ID='<Team ID>' \
  APPLE__CLIENT_ID='<Services ID>' \
  APPLE__KEY_ID='<Key ID>' \
  APPLE__REDIRECT_URI='https://couplefins.com/api/v1/auth/apple/callback' \
  APPLE__PRIVATE_KEY="$(cat AuthKey_<Key ID>.p8)"
```

The app signs a fresh five-minute client secret from the key for each sign-in,
so nothing needs rotating. Apple will not redirect to `localhost`, so the flow
works only on the deployed app.

Two details in that database URL matter:

- **`+asyncpg`** — the app's connect arguments for the pooler are asyncpg's, and
  it derives its migration URL by swapping this for `+psycopg`.
- **the `-pooler` endpoint** — the app keys off that literal substring to switch
  to `NullPool` with the statement cache disabled, which PgBouncer's transaction
  pooling requires.

Then:

```bash
fly deploy
fly scale count 1     # assert a single machine; see below
```

Every `fly secrets set` restarts the machine, which re-runs migrations and
seeds. Batch them into one command.

## Deploying

Tagging is the deploy. `.github/workflows/release.yml` fires on a `v*` tag: it
extracts that version's section from `CHANGELOG.md` (failing if there isn't
one), publishes a GitHub Release, then runs `flyctl deploy --remote-only`.

```bash
git tag vX.Y.Z && git push origin main --tags
```

Manual escape hatch: `fly deploy --ha=false`.

Always pass `--ha=false`. Fly otherwise provisions a second machine for high
availability — which is precisely what this app cannot have (see below). The
first deploy did exactly that and the extra machine had to be destroyed.

## Why exactly one machine

Not a cost decision. Two in-process singletons would split across instances:

- `src/infrastructure/events/event_bus.py` fans SSE out in-process, so a
  mutation on one machine would never reach a client connected to the other.
- `src/interface/api/rate_limit.py` is an in-process fixed-window counter.

`auto_stop_machines = 'off'` keeps Fly's proxy from stopping the machine on its
own, and `--ha=false` on every deploy stops Fly adding one. Verify with
`fly status` after any deploy: the Machines table must have exactly one row.

## Migrations

They run in the app's lifespan on every boot, not as a Fly `release_command`.
A failed migration fails startup, the health check never passes, and Fly aborts
the release with the previous machine still serving — the same protection as a
release command, without a second migration path to keep in step.

Migrations 0020 to 0027 are new in this version, and production has never run them.
One of them was edited in place while it was unreleased, so a development or scratch
database that reached 0021 or later before the cutover is rebuilt from a fresh dump
(`scripts/restore-test.sh --keep`), not upgraded.

Downgrading past 0028 drops `persons.session_version`, and upgrading again sets it
to 0 for everyone, which revives every session token that was ended. Rotate
`AUTH__JWT_SECRET` after such a downgrade.

There is deliberately no `sqlalchemy.url` in `alembic.ini`: `alembic/env.py`
prefers that value and falls back to settings only when it is empty, so a value
there would send every CLI `alembic upgrade` to localhost regardless of
`DATABASE__URL`.

## Health checks

Two endpoints, for two audiences:

| Endpoint | Queries the DB | Used by |
|---|---|---|
| `/api/v1/health` | yes | the frontend's schema-version guard |
| `/api/v1/health/live` | no | the Fly health check |

The platform probe must not touch the database. At a 30-second interval it
would reset Neon's autosuspend timer permanently, and a brief database outage
would restart the machine into a startup path that needs that same database.

## Deploy characteristics worth knowing

- **A deploy with a browser tab open pauses for up to 30 seconds.**
  `/api/v1/events` is an SSE stream that never ends on its own, and uvicorn
  drains connections *before* running lifespan shutdown — so a shutdown signal
  from the app would arrive too late. `--timeout-graceful-shutdown 30` is the
  bound. It is not lower because a chat reply legitimately streams for tens of
  seconds; it is under Fly's 60s `kill_timeout` so shutdown always completes
  cleanly. The frontend's `EventSource` reconnects on its own.
- **Rotating `AUTH__JWT_SECRET` logs both people out**, since tokens are signed
  with it and last 7 days. To log out one person only, use Account → "Log out
  everywhere", or change their password: either raises `persons.session_version`,
  and a session token carrying an older number is refused.
- **The app refuses to start with `AUTH__COOKIE_SECURE=true` and no
  `AUTH__JWT_SECRET`**, because the development secret is public.
- **Password checks are rate-limited in memory**, right or wrong: logins, and
  checks of a signed-in person's own password. A device without a known-device
  cookie for the name gets 10 per name from one client address, 30 per address,
  and 50 per name across addresses in each 15-minute window; a known device gets
  20 of its own and skips the rest (`AUTH__LOGIN_ATTEMPTS_*`), answered 429 past
  that. An IPv6 address counts as its /64, an IPv4-mapped one as its IPv4
  address, and a value that does not parse as an address shares one key. A
  restart resets the counts. Each refused login logs `login_refused` with the
  name (at most 50 characters), the address, whether the device was known, and
  the reason.
- **The known-device cookie** (`couplefins_device`, `Path=/api/v1/auth`,
  HttpOnly, Secure over HTTPS, SameSite=Lax) is set at each login and password
  change, and lasts `AUTH__KNOWN_DEVICE_DAYS` (90, at most 3,650) from the last
  one. It is signed with a key derived from `AUTH__JWT_SECRET`, so rotating the
  secret forgets every device, and it names the person and their session number,
  so it counts only for that person until their sessions next end. An
  already-known device that chooses "Log out everywhere" is renewed. Nothing but
  a password or Apple at that moment makes a device known; linking an Apple ID
  takes the password.
- **A person locked out on every device** (the 50-per-name budget spent, and
  no known device, as after a partner or operator reset, which also unlinks
  their Apple ID) gets back in when the stranger stops. To clear every count at
  once, restart the app: `fly apps restart couplefins`.
- **The address is `Fly-Client-IP`.** Fly documents it as added by Fly Proxy, as
  "the IP address of the client from the perspective of Fly Proxy"
  ([request headers](https://fly.io/docs/networking/request-headers/)). The
  documentation does not say whether the proxy replaces a value the client sent,
  so the limit assumes it does. A client that reaches the app without the proxy,
  for example over Fly's private network, can choose its own address.
- **Request bodies on `/api/v1/auth` and `/api/v1/persons/setup` are capped at
  16 KiB** (413), and names at 50 characters and passwords at 1,024 (422), so a
  stranger cannot make the app hash, count, or log a huge value.
- **Logs are stdout only** (`fly logs`). `LOGGING__FILE_PATH` is unset in
  production on purpose — a rotating file on an ephemeral disk is write-only.

## Backups

Three scripts, all reading `BACKUP__*` and `RESTORE__*` from the environment or `.env`
(`.env.example` lists them). The logic is in `src/ops/backup.py` and
`src/ops/restore_check.py`.

| Script | Does |
|---|---|
| `scripts/backup-neon.sh` | Dumps the database (custom format) to `backups/`, with row counts per table from the same snapshot in `couplefins-<timestamp>.counts.tsv`, then prunes |
| `scripts/backup-nightly.sh` | The launchd job: the above plus `--off-machine`, and a macOS notification on failure |
| `scripts/restore-test.sh` | Restores the newest good dump into a scratch database, compares counts, boots the app against it, and deletes it |

A dump is kept only if `pg_dump` exits 0, the file is at least `BACKUP__MIN_BYTES`
(64 KiB; an empty schema is about 40 KiB), `pg_restore --list` reads it, and the
database had an `alembic_version` row. Otherwise the script exits non-zero, leaves no
new file, and says why. A good dump is one with its counts file beside it. The prune
removes good dumps older than `BACKUP__RETENTION_DAYS` (7) but never the newest
`BACKUP__KEEP` (7), whatever their age. Older `couplefins-*.sql.gz` files from the
previous script are left alone.

**What it needs.** `pg_dump`, `pg_restore`, and a major version at least the server's
(`brew install libpq`; it is keg-only, so the install step puts
`/opt/homebrew/opt/libpq/bin` on the job's PATH, or set `BACKUP__PG_BIN_DIR`).
`BACKUP__DATABASE_URL` is the **direct** endpoint: `pg_dump` does not work through the
pooler, and the script refuses a `-pooler` host. The password goes to `pg_dump` in
`PGPASSWORD`, never on its command line.

**Nightly, off the machine.** Set `BACKUP__COPY_DIR` to a folder that is not on this
machine's disk (a mounted drive or a synced cloud folder), then:

```bash
scripts/install-backup-job.sh 3     # daily at 03:15 local; launchd runs a missed night on wake
launchctl kickstart gui/$(id -u)/com.couplefins.backup   # run once now
```

The job logs to `~/Library/Logs/couplefins-backup.log`. Each copy is checked to have the
local file's name and size, and the copy folder keeps the newest `BACKUP__COPY_KEEP`
(30). With `BACKUP__AGE_RECIPIENTS_FILE` set, the dump is encrypted with
[age](https://age-encryption.org) before it leaves the machine (`<name>.dump.age`); keep
the identity file in the password manager, since a lost key loses every copy.

**Neon's own restore window.** Neon keeps change history for instant restore: by its
plans page (read 2026-12-09), 6 hours on Free, default 1 day on paid plans, up to 7 days
on Launch and 30 days on Scale, set per project in the console under Settings, Postgres,
History window. The nightly dumps cover what falls outside that window. Record the
project's setting here when it changes: 6 hours (21,600 seconds), as read with
`neonctl projects list` on 2026-12-11.

**Restore test.** Monthly, and before each version with a tracker migration ships:

```bash
scripts/restore-test.sh                   # Neon if NEON_API_KEY is set, else local
scripts/restore-test.sh --target local    # into a new database on RESTORE__LOCAL_ADMIN_URL
scripts/restore-test.sh --target neon     # into a scratch branch (RESTORE__NEON_PROJECT_ID, NEON_API_KEY)
scripts/restore-test.sh backups/couplefins-<timestamp>.dump   # a given dump
scripts/restore-test.sh --keep            # leave it for a rehearsal import, then drop it yourself
```

On Neon it first waits up to 60 seconds for the new database to accept connections. It passes when every table's count equals the counts file (a table missing on either
side is named) and the app, booted against the copy, reports `schema_ok: true` on
`/api/v1/health`. Booting applies newer migrations, so the test also rehearses them on
real data. The scratch database is deleted after a pass and after a failure; a Neon
scratch branch also expires after a day.

## Rehearsing the import (before the cutover)

The pages are checked against data shaped like the household's, on a throwaway copy only
the maintainer uses; production keeps one record throughout. Each rehearsal starts fresh:

1. `scripts/restore-test.sh --keep` restores the newest dump into a scratch database (or
   `--target neon` into a scratch branch) and prints its name as `host/database`, without
   credentials.
2. Compose the scratch URL with `+asyncpg` (`postgresql+asyncpg://USER:PASS@host/database`)
   and run the app against it with the tracker closed (the import is refused once it is
   open): `DATABASE__URL=<the step 2 URL> pnpm dev`.
3. Make the importer's token on the scratch database:
   `DATABASE__URL=<the step 2 URL> uv run python -m src.cli tokens create importer --role importer --expires 7d`.
4. Run the private importer against `http://localhost:8001` with that token, then read
   `GET /api/ext/v1/tracker/checks` with it: `passed` must be true and the counts must
   match the importer's manifest.
5. Restart the app with `TRACKER__OPEN=true` and check each Work page at phone and laptop
   width.
6. Drop the scratch database (`dropdb`, or `neonctl branches delete`) when done, after a
   pass and after a failure.

## The work tracker's cutover

The tracker is closed in production (`TRACKER__OPEN` unset, so false) until this run.
Every step changes production, so the maintainer runs it. In order:

1. **Back up and prove it.** `scripts/backup-neon.sh`, then `scripts/restore-test.sh
   --target neon` against that dump; both must pass. Back up the old tracker's own
   stores too (outside this repo).
2. **Freeze the old tracker** (outside this repo: pause the sync job, stop the agents
   that write the old tables).
3. **Make the importer's token** for the run only:
   `uv run python -m src.cli tokens create importer --role importer --expires 7d`
   against production's direct `DATABASE__URL`; keep it in the Keychain.
4. **Import** with the private importer (outside this repo), which posts to
   `POST /api/ext/v1/tracker/import` and writes its manifest: counts by type then status,
   the number of links, and the number of former IDs, as JSON
   (`{"counts": {"task": {"open": 61}}, "links": 140, "former_ids": 300}`).
5. **Check:** `uv run python -m src.cli tracker checks --expect manifest.json`. It prints
   the counts and exits non-zero on any count, link, or former-ID difference, any loop,
   and any open task or decision outside a project or without an owner. Trace a sample of
   rows by former ID in `GET /api/ext/v1/tracker/checks` (`former_ids`).
6. **Open the tracker:** `fly secrets set TRACKER__OPEN=true` (the machine restarts; Work
   appears in the navigation). Check that the first view shows the imported records, and
   that your own tick (through the sync job), notice, and page edit each reach the app.
   The sync job needs a `sync` token and each writing agent an `agent-write` token; if
   one is missing, make it on the Settings page (it asks for your password) or with
   `uv run python -m src.cli tokens create <name> --role sync --expires 365d` (an agent:
   `--role agent-write --for <their name as shown in the app>`).
7. **Revoke the importer:** `uv run python -m src.cli tokens revoke importer`. From
   step 6 on, the app refuses an import (409 `TRACKER_OPEN`) whatever the token.
8. **Set the old tracker read-only** (outside this repo; nothing is deleted).

To back out before step 6, leave the tracker closed and revoke the importer's token
(step 7's command). Then empty the tracker's tables, in one transaction, against
production's direct `DATABASE__URL`:

```sql
BEGIN;
TRUNCATE parties, places, work_items, work_item_former_ids, work_item_dates,
  work_item_places, work_links, tracker_changes, tracker_import_keys,
  priority_list_step_items, work_captures;
ALTER SEQUENCE work_item_ref_seq RESTART WITH 1;
COMMIT;
```

Then restart the app (`fly apps restart`): it holds the tracker's version in memory, and
until the next write that version still names a change the back-out removed, while the
export answers `null`.

Keep step 2's sync job paused until the back-out is done and the import has run again:
its money push (`PUT /api/ext/v1/money/snapshots`) works while the tracker is closed, and
a push in between could leave `cost_line_snapshots.item_ref` naming refs that the second
import gives to other items.

The first nine tables are the ones the import writes; `priority_list_step_items` and
`work_captures` hold foreign keys to `work_items`, so `TRUNCATE` needs them in the list
(no `CASCADE`). People, service tokens, and the finance tables are not touched. Step 1's
dump is never restored over production: it would lose the uploads and settlements made
since.

## Configuration reference

Non-secret values live in `fly.toml`'s `[env]` and are versioned with the code:
`LOGGING__OUTPUT=json`, `LOGGING__LEVEL=INFO`, `AUTH__COOKIE_SECURE=true`,
`AUTH__COOKIE_SAMESITE=lax`, `CORS_ORIGINS=[]`, `CANONICAL_HOST=couplefins.com`.

`CANONICAL_HOST` redirects (308) a request for any other hostname to
`couplefins.com`. The session cookie is host-only, so each hostname would
otherwise hold its own login. `/api/v1/health` is exempt, because Fly's health
checks reach the machine by its own address.

`CORS_ORIGINS` is empty because the frontend is served from the API's own
origin, so CORS never comes into play — and an empty list also stops the
development default (`http://localhost:5174`) from being a credentialed origin
against production.

`AUTH__LOGIN_ATTEMPTS_PER_NAME`, `AUTH__LOGIN_ATTEMPTS_PER_ADDRESS`,
`AUTH__LOGIN_ATTEMPTS_PER_NAME_EVERYWHERE`, `AUTH__LOGIN_ATTEMPTS_PER_KNOWN_DEVICE`,
and `AUTH__LOGIN_WINDOW_SECONDS` size the password limit, and
`AUTH__KNOWN_DEVICE_DAYS` the known-device cookie's life; the defaults suit
production, and the test suite raises the limits.

Every response carries a Content-Security-Policy, `X-Content-Type-Options`,
`X-Frame-Options`, and `Referrer-Policy`, and over HTTPS (`AUTH__COOKIE_SECURE`)
HSTS. The policy allows scripts from the app's own origin plus the hash of each
inline script in the built `index.html`, computed at startup, and fonts from
Fontshare and Google Fonts. A new external origin in `web/index.html` needs a
matching entry in `src/interface/api/security_headers.py`.

`HOUSEHOLD__TIME_ZONE` is the household's IANA time zone name. It sets the
household's "today" (late and due-soon work, flags, the first view, the daily notice's
date and its "New since" day, the House page, the default month of Budget, Insights,
and the dashboard, the month a payment with no named months covers, and a token's
expiry date). It defaults to `UTC`, which in a US evening reads as tomorrow, so set it
in production with `fly secrets set HOUSEHOLD__TIME_ZONE=<IANA name>`; it is kept out
of `fly.toml` because it says where the household lives. Stored times stay UTC. A name
the zone database does not hold stops the app at boot.

Secrets live in `fly secrets` and are never committed. `.env.example` lists the
local settings, not `TRACKER__OPEN`, `CANONICAL_HOST`, `CORS_ORIGINS`, or
`HOUSEHOLD__TIME_ZONE`.

## CI

| Workflow | Trigger | Does |
|---|---|---|
| `ci.yml` | push/PR to `main` | Python gate against a per-PR Neon branch, web gate, Docker build |
| `release.yml` | `v*` tag | GitHub Release from `CHANGELOG.md`, then `flyctl deploy` |
| `neon-cleanup.yml` | PR closed | Deletes that PR's Neon branch |

Required repository configuration: secrets `NEON_API_KEY` and `FLY_API_TOKEN`
(`fly tokens create deploy -x 999999h`), and variable `NEON_PROJECT_ID`.

The Docker build job exists because the Dockerfile would otherwise first be
built by `flyctl deploy` — which runs *after* the GitHub Release is published,
so a broken build would leave a public tag pointing at undeployable code.

## Testing the production image locally

Build and run what Fly builds, against a disposable database — never the
production branch, and not the `docker-compose.yml` test database if the
integration suite might run, since it truncates every table on teardown.

```bash
docker build --target runtime -t couplefins:local .
docker run --rm -p 8080:8000 \
  -e DATABASE__URL='postgresql+asyncpg://...' \
  -e AUTH__JWT_SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')" \
  -e AUTH__COOKIE_SECURE=false \
  -e LOGGING__OUTPUT=json \
  couplefins:local
```

`AUTH__COOKIE_SECURE=false` only because you will browse it over plain HTTP.

Worth checking, each catching a distinct failure: `/api/v1/health/live`
answers; `/api/v1/health` reports the expected `schema_current`;
`category_groups_seeded` appears in the logs (the fixture reached the image);
`/` and a deep link like `/settle-up` both return `index.html`;
`/api/v1/nope` returns 404 with an `error.code` envelope rather than the app
shell; and logging in works.
