# Player Three — specification

Status: draft v1 · 2026-12-20 · owner: jsantora

Player Three is a remote MCP server that answers questions about a person's game library ("what should I play tonight?", "what haven't I touched?", "what can I play with my kid?"). It is the **homelab** sibling of Player Two: the same idea and the same tools, but it runs on the **hogwarts k3s cluster**, signs people in through **Authentik**, stores everything in **SQLite**, and syncs from a **Kubernetes CronJob**. It costs nothing beyond the hardware already running.

Player Two (AgentCore Gateway, Cognito, DynamoDB) is a separate project. The two share design ideas, not code.

## 1. Goals

1. Answer library questions from four MCP clients on day one: **Claude Desktop / claude.ai, Claude Code, ChatGPT, Hermes Agent**.
2. Give the model **good, structured data and let it reason**. The server filters and aggregates; it never interprets natural language or ranks recommendations.
3. **Multi-user**: household and friends, each with their own library. The owner (jsantora) is the first user and the admin.
4. **Homelab-native**: one container image, one Helm chart in hogwarts, deployed by Argo CD. No cloud services and no monthly bill.
5. Steam only in v1, with a **platform seam** so other stores can be added later.
6. **Simple to operate**: one pod, one CronJob, one SQLite file, one Kubernetes Secret.

## 2. Non-goals (v1)

| Cut | Why |
|---|---|
| Support for identity providers other than Authentik | Can't be tested here. The code uses plain OIDC with values from config, so another provider may work, but nothing is promised or documented |
| Docker Compose, a published Helm chart, packaging for other people | Simplicity. The repo is public; the deployment is hogwarts |
| Web UI or dashboard | Scope that killed steamcache and game-djinn. The MCP clients are the UI |
| Other platforms (Xbox, GOG, …) | Seam only. game-djinn collapsed under multi-platform scope |
| Server-side natural-language parsing | steam-librarian parsed NL with regexes and sampling, duplicating the model badly |
| MCP sampling, elicitation, resources, prompts, completions | Clients don't use them reliably ("Oops All Tools") |
| Recommendation engine or scoring | The model reasons over the data |
| An unauthenticated mode, even for LAN-only use | An open MCP server on a home network is a foot-gun |
| Postgres, more than one replica | One writer and a few MB of data; SQLite is enough (§9) |
| Friends' library overlap, wishlist and sales | Planned for **v2** |
| Stubbed or mocked code presented as working | game-djinn's failure mode. A feature is real or absent |

## 3. Users and roles

| Role | Who | Can |
|---|---|---|
| `player` | A member of the Authentik group `player-three-users` | Player tools against **their own** library, and link their own Steam account |
| `admin` | Also a member of `player-three-admins` (jsantora at launch) | Player tools plus admin tools |

**Authentik decides who may sign in; Player Three decides nothing about that.** The Authentik application is bound to `player-three-users`, so anyone outside that group never gets a token. The role comes from the token's `groups` claim on every request; it is not stored.

A user record is created on the first authenticated request, keyed by the token's `(iss, sub)`. The person then links a Steam account with `link_steam` (§8). There are no admin tools for creating or removing people: an admin adds someone to the Authentik group, and removes them by taking them out of it.

Removing someone from the group stops new tokens at once; an access token already issued keeps working until it expires (15 minutes, §5). Their stored data stays until an admin deletes it with the CLI (`player-three users delete`, §8), and their syncs stop when they go dormant (§10).

## 4. Architecture summary

Full rationale and diagrams: the architecture proposal artifact (linked in the README).

```
MCP client ──OAuth 2.1 + PKCE (pre-registered client id)──▶ Authentik (auth.wearearobot.com)
MCP client ──HTTPS + Bearer JWT──▶ router :443 ──▶ MetalLB ──▶ Traefik
   ├─ CrowdSec bouncer, rate limit (per token and per IP)
   └─ player-three Service ──▶ Deployment (1 pod): `player-three serve`
          ├─ verifies the JWT locally (Authentik JWKS): iss, aud, exp, signature, groups
          ├─ resolves the user by (iss, sub); role from groups
          └─ tools ──▶ SQLite (WAL) on a Longhorn RWO volume
CronJob every 5 min: `player-three sync --due` (same image, same node, same volume)
   └─ Steam Web API / Steam store / IGDB ──▶ SQLite
```

### 4.1 Components

| Component | Choice | Notes |
|---|---|---|
| MCP endpoint | `https://player-three.wearearobot.com/mcp`, streamable HTTP, **stateless**, official `mcp` Python SDK (V6) | Stateless so a pod restart never breaks client sessions. Tools only |
| Identity provider | Authentik (already in hogwarts), one OAuth2/OpenID provider `player-three` | Declared in a hogwarts blueprint. See §5 |
| Token validation | In-process, against Authentik's JWKS (cached, refreshed on unknown `kid`) | PyJWT behind the `mcp` SDK's `TokenVerifier` hook; never hand-written parsing (V6) |
| Ingress | Router forwards 80/443 to MetalLB; Traefik IngressRoute with a cert-manager certificate | The same path as the existing public apps (`auth`, `seerr`, `tautulli`) |
| Abuse control | CrowdSec bouncer on the route; Traefik rate limit keyed on the `Authorization` header (60/min) and a per-IP limit for unauthenticated requests | The rate limit stands in for Gateway's per-user limits (V9) |
| App | Python 3.13, one Deployment, 1 replica, `strategy: Recreate` | `player-three serve` |
| Sync | Kubernetes CronJob, `*/5 * * * *`, `concurrencyPolicy: Forbid` | `player-three sync --due`; same image. See §10 |
| Storage | SQLite in WAL mode on a Longhorn **ReadWriteOnce** PVC | Never NFS; never `ReadWriteOncePod` (it would lock the CronJob out). See §9 |
| Backups | Longhorn recurring backups of the volume, plus a daily `VACUUM INTO` copy | Playtime history is the one dataset Steam can't give back (V8) |
| Secrets | One Kubernetes Secret, created by hand, referenced by name | `STEAM_API_KEY`, `IGDB_CLIENT_ID`, `IGDB_CLIENT_SECRET`. Never in git or values files |
| Image | `ghcr.io/jimsantora/player-three`, amd64, built by GitHub Actions | Renovate in hogwarts bumps the pinned tag and digest |
| Deployment | Custom chart `charts/player-three` in hogwarts, Argo CD Application | Like the other hogwarts charts: defaults plus `-hogwarts` values |
| Telemetry | JSON logs to stdout (Alloy → Loki); `/metrics` on a separate, non-ingress port (ServiceMonitor) | No request or response bodies in logs; never the token |
| Alerts | PrometheusRule through the existing Alertmanager | Sync job failed, no successful sync in 26 h, pod restarts, 5xx rate |

## 5. Authentication

Player Three is an **OAuth resource server**. It never sees passwords, never issues tokens and never forwards one.

**Discovery.** An unauthenticated request to `/mcp` gets `401` with `WWW-Authenticate: Bearer resource_metadata="https://player-three.wearearobot.com/.well-known/oauth-protected-resource/mcp"`. The path carries the resource's own path `/mcp`, as RFC 9728 §3.1 requires; the bare `/.well-known/oauth-protected-resource` is added as an alias only if a client probes it in testing (V1). That document names one authorization server: the Authentik issuer `https://auth.wearearobot.com/application/o/player-three/`. Clients read Authentik's metadata from `<issuer>.well-known/openid-configuration`. If a client looks only for `/.well-known/oauth-authorization-server` (on the issuer by path insertion, or on the MCP host as the 2025-03-26 spec did), the server will serve a copy of Authentik's metadata at that path. That fallback is built only if a client needs it in testing (V1).

**Authentik provider** (hogwarts blueprint), one for all clients. Authentik gives each provider its own issuer, and protected-resource metadata names one, so one provider per client would break discovery.

| Setting | Value | Why |
|---|---|---|
| Client type | Public, PKCE (S256) required | No secret to hand out to four clients. If a client insists on a secret, the provider becomes confidential and every client gets it (V4) |
| Redirect URIs | strict `https://claude.ai/api/mcp/auth_callback`; strict ChatGPT connector callback (copied from ChatGPT at setup); **regex** `^http://(localhost\|127\.0\.0\.1):\d+/.*$` for Claude Code and Hermes | Loopback ports are random (V5) |
| Signing key | An RSA key from Authentik's certificate store | **Required.** Without one, Authentik signs with HS256 using the client secret, and a public client has none, so the server could not verify tokens |
| Issuer mode | Per provider | Gives the issuer above |
| Scopes | `openid`, `profile` (carries `groups`), `offline_access` | `groups` gives the role |
| Access token | 15 minutes | Bounds how long a removed user keeps access |
| Refresh token | 30 days | Clients renew silently |
| Application binding | Group `player-three-users` | Who may sign in at all |
| Sign-in source | Whatever Authentik already uses for people (e.g. Google) | Not this project's decision |

**What the server checks on every request** (all must pass, or `401`):

1. A `Bearer` token is present and is a JWT. Opaque tokens are not supported.
2. The signature verifies against the issuer's JWKS, using **only** the algorithm the key declares (RS256). `none` and HMAC algorithms are refused.
3. `iss` equals the configured issuer **exactly**, including `https` (V2).
4. `aud` equals the provider's client id. Authentik doesn't support RFC 8707 resource indicators, so `aud` is the client id; the provider is dedicated to Player Three, so that binds the token to this server.
5. `exp` is in the future and `nbf` (if present) is past, with 60 s leeway.
6. `groups` contains `player-three-users`. Admin tools also need `player-three-admins`; without it they are hidden from `tools/list`, and a call is refused as an unknown tool. That refusal is a JSON-RPC error inside the `200` response, not an HTTP `403`: MCP carries tool calls inside JSON-RPC, so HTTP status can't vary per tool.

The transport's Host-header check (DNS-rebinding protection) stays on and allows only `player-three.wearearobot.com`.

Then it looks up or creates the user by `(iss, sub)` and updates `last_seen_at`. Client registration: none of the clients can register dynamically with Authentik (no CIMD or anonymous DCR), so each is configured once with the provider's client id: Claude Code `--client-id`, Hermes `oauth.client_id`, and the "your own OAuth client" option in claude.ai and ChatGPT (V1, V4).

**Why the Player Two machinery is gone.** There is no gateway between the client and the code, so there is no interceptor, no identity header to spoof or sign, no function another role could invoke directly, and no policy engine. The process that runs the tools verified the token itself, in memory, a moment earlier.

### Security invariants (tests must prove each)

| # | Invariant |
|---|---|
| S1 | Identity comes only from the verified token. No tool that reads data takes a user id or Steam ID for the caller's own data; `link_steam`'s account argument names the account to link, never whose data to read. |
| S2 | A request with a missing, malformed, expired, wrongly signed, `alg: none`, HMAC-signed, wrong-issuer (including `http://`) or wrong-audience token is refused before any tool runs. |
| S3 | The token is never logged, stored, put in a metric label, or sent anywhere. Steam and IGDB are called with the server's own keys. This covers the `AccessToken` object the MCP SDK keeps in request context (it holds the raw token), not only the `Authorization` header. |
| S4 | A user without `player-three-admins` cannot list or call an admin tool. |
| S5 | User A's tool calls can never read or change user B's data: every repository function that touches user data takes the caller's user id, and no query omits it. |
| S6 | A Steam account links to at most one user (a unique constraint, not a check in code). |
| S7 | The pods hold no Kubernetes API credentials, run as non-root with a read-only root filesystem, and can reach only Steam, IGDB, Authentik and DNS (NetworkPolicy). |

## 6. Authorization

No policy engine. Two rules, both in code, both tested:

- **Player vs admin** comes from the `groups` claim on each request (§5). `tools/list` returns admin tools only to admins, and `tools/call` re-checks, so a player who guesses an admin tool's name gets the same "unknown tool" error as for a tool that doesn't exist (S4).
- **Own data only** comes from the user id, which the tool handler receives from the auth layer, never from arguments (S1, S5).

Cedar (`cedarpy`) could express these rules in-process later. With two rules it would add a dependency and nothing else.

## 7. Process model

One image, three subcommands:

| Command | Runs as | Does |
|---|---|---|
| `player-three serve` | Deployment, 1 replica | MCP over streamable HTTP on `:8080`, `/metrics` on `:9090`, health on `/healthz` (liveness) and `/readyz` (DB open, migrations current) |
| `player-three sync --due` | CronJob every 5 min | Does whatever sync work is due, within a time budget, then exits (§10) |
| `player-three migrate` / `users …` | Deployment init container / `kubectl exec` | Schema migrations before `serve` starts; rare admin operations that shouldn't be MCP tools (`users list`, `users delete <id>`) |

**Why the sync isn't in the server process.** Kubernetes owns the schedule: job history, failure alerts (`KubeJobFailed`), manual runs (`kubectl create job --from=cronjob/player-three-sync now`) and a clean restart for each run come free.

**How two processes share one SQLite file.** A Longhorn RWO volume is attached to one **node**, and any number of pods on that node can mount it. The CronJob's pod template has a **required** pod affinity to the app's pods (`topologyKey: kubernetes.io/hostname`), so it always lands on the node where the volume is attached. Longhorn presents a block device with a local filesystem, so SQLite's file locking works across the two processes (V7). If the app moves nodes, the job follows; a run that can't schedule within `startingDeadlineSeconds` is skipped, which is harmless because the next run picks up whatever is due.

**The app never starts Jobs.** `trigger_sync` writes a request row; the next CronJob run picks it up within 5 minutes. Giving an internet-facing pod permission to create pods would be a privilege-escalation path.

## 8. Tools (v1)

Every tool's input and output schema comes from Pydantic models; `scripts/gen_tool_schemas.py` writes `build/tool_schemas.json`, and CI fails if it drifts from the code.

Games are addressed as `game_id = "<platform>:<id>"` (e.g. `steam:620`). Tools also accept a bare Steam app id or a name (best match, with alternatives returned when ambiguous).

### Player tools

| Tool | Purpose | Data | Live? |
|---|---|---|---|
| `whoami` | Caller's user id, display name, role, linked accounts and their status, last sync, next sync | users | no |
| `link_steam` | Link (or replace) the caller's Steam account from a Steam ID, profile URL or vanity name (`ResolveVanityURL`), or unlink it. Refused if the account is linked to someone else. Queues a first sync | users | resolves vanity names live |
| `search_library` | The one filter tool: name text, genres, categories, tags, platforms, Deck status, VR, controller support, max age (ESRB/PEGI) and excluded content descriptors, played state (unplayed / played / abandoned), playtime range, last-played range, min review %, max time-to-beat, sort, limit/cursor | library + catalog | no |
| `list_facets` | The genres, categories, tags and Deck statuses present in the caller's library, with counts, so the model builds valid filters | library + catalog | no |
| `get_game` | Everything about one game: metadata, tags, ratings, reviews, price, Deck status, time to beat, the caller's playtime and achievement summary | library + catalog | no |
| `library_stats` | Totals, top genres and tags by playtime, unplayed count, Deck breakdown, completion, **value** (sum of current and regular prices) | library + catalog | no |
| `recently_played` | Last two weeks of play | Steam | **yes**, 2 s timeout, falls back to stored data with a staleness flag |
| `playtime_history` | Playtime over a date range, per game or library, by day/week/month, top movers | snapshots | no |
| `achievements` | One game's progress, locked achievements with global rarity | achievements | refreshes on demand if older than 24 h |

### Admin tools

| Tool | Purpose |
|---|---|
| `list_users` | All users: id, display name, linked accounts, status (`active` / `dormant`), last seen, last sync |
| `set_user_link` | Reassign or remove a user's Steam link (`user_id`, `account` or `null`). Settles a disputed claim; the only tool that takes another user's id |
| `sync_status` | Last and next sync per user, pending requests, catalog backlog, recent errors, last CronJob run |
| `trigger_sync` | Queue a library sync for a user (default: the caller). Returns `queued`, `already queued` or `cooling down` (10 minutes after a finished sync) |

Thirteen tools. Deleting a user's data is deliberately **not** a tool: it is `player-three users delete <id>` via `kubectl exec`, so no model can do it.

**Steam self-linking.** Anyone in the group can link any Steam account that isn't already linked; the first claim wins and an admin can reassign it. No proof of ownership is required, because Steam's API only returns data for public profiles: a false claim exposes nothing that isn't already public. "Sign in through Steam" as proof is v2.

Value caveat: Steam doesn't expose what was paid, so "value" means current and regular store prices.

## 9. Data model (SQLite)

One file, `/data/player-three.db`. WAL journal mode, `busy_timeout = 5000`, `foreign_keys = ON`, short write transactions. Plain `sqlite3` from the standard library, no ORM. Schema changes are numbered SQL files in `src/player_three/store/migrations/`, applied in order by `player-three migrate` and recorded in `schema_version`.

| Table | Key | Columns |
|---|---|---|
| `users` | `id` (text, random) · unique `(issuer, sub)` | `display_name`, `email` (informational only), `status` (`active` / `dormant`), `created_at`, `last_seen_at` |
| `linked_accounts` | `(user_id, platform)` · **unique `(platform, account_id)`** | `account_id` (Steam ID in v1), `display_name`, `status` (`active` / `relink_required`), `linked_at`; v2 credentialed platforms add `token_ct` |
| `library` | `(user_id, game_id)` | `playtime_forever_min`, `playtime_2weeks_min`, `last_played_at`, `ach_unlocked` |
| `playtime_snapshots` | `(user_id, day, game_id)` | `playtime_forever_min` (written only when it changed) |
| `achievement_unlocks` | `(user_id, game_id, api_name)` | `unlocked_at` |
| `achievement_fetches` | `(user_id, game_id)` | `fetched_at` |
| `games` | `game_id` | name, release date, Deck category, VR, controller, ESRB/PEGI, review score/label/%, price current/regular, `igdb_id`, TTB main/extra/complete, `ach_total`, per-source `*_fetched_at` |
| `game_genres`, `game_categories`, `game_tags` | `(game_id, id)` | tag `weight`; names in `tags (tag_id, lang, name)` |
| `games_fts` | FTS5 over `games.name` | name search |
| `achievement_defs` | `(game_id, api_name)` | display name, description, hidden, icon URLs, `global_pct`, `schema_fetched_at`, `pct_fetched_at` |
| `sync_state` | `user_id` | `status`, `lease_until`, `next_sync_at`, `last_started`, `last_finished`, `error` |
| `sync_requests` | `id` | `user_id`, `requested_by`, `requested_at`, `picked_at` |
| `catalog_queue` | `game_id` | `reason`, `enqueued_at`, `attempts`, `not_before` |
| `job_runs` | `id` | `started_at`, `finished_at`, `outcome`, counts (feeds `sync_status` and metrics) |

The catalog (`games` and its tag tables, `achievement_defs`) is shared by all users, so each game is enriched once; achievement definitions and global rarity are stored once per game, and each user stores only which ones they unlocked and when. Filters are SQL over indexed columns; a 1,500-game library needs no precomputed view. Playtime history starts on the first sync; Steam has no history API.

Each platform's copy of a game is its own row (`steam:620`; later e.g. `psn:<id>`). `igdb_id`, resolved through IGDB `external_games`, is what will group copies of one game across platforms; v1 stores it, and cross-platform grouping is v2.

**Storage rules** (in the chart's README and values comments): a local block filesystem (Longhorn; iSCSI is fine), never NFS, whose locking SQLite can't trust; `ReadWriteOnce`, never `ReadWriteOncePod`.

**Backups.** Longhorn recurring snapshots and backups of the volume (crash-consistent, which WAL mode survives), plus a daily `VACUUM INTO /data/backups/player-three-<date>.db` from the sync job, keeping 7. A restore is tested once in M5.

## 10. Sync

A CronJob runs `player-three sync --due` every 5 minutes with `concurrencyPolicy: Forbid`, `startingDeadlineSeconds: 240`, `backoffLimit: 1`, `activeDeadlineSeconds: 600`, a time zone, and history limits of 3 successful and 3 failed jobs. Each run, in order, until its time budget (4 minutes) is spent:

1. **Requested syncs**: unpicked rows in `sync_requests` (from `link_steam` and `trigger_sync`).
2. **Due syncs**: `active` users with a Steam link whose `next_sync_at` has passed (daily, around 10:00 local). Each user sync: take the lease → `GetOwnedGames` → upsert library, write changed snapshots → refresh unlocks (`GetPlayerAchievements`, one call per game) for games played in the last 14 days → queue missing or stale catalog games → set `next_sync_at`, release the lease.
3. **Catalog backlog**: drain `catalog_queue` within Steam's limits (about 180 `appdetails` calls per run; Steam allows about 200 per 5 minutes). Also, when due: `IStoreBrowseService/GetItems` batched (tags, Deck, reviews, categories, platforms, price) weekly; IGDB time to beat monthly; achievement definitions (`GetSchemaForGame`) once per game someone has unlocks for, again when Steam's count differs from `ach_total`; global rarity weekly for games anyone played in 30 days.
4. **Daily housekeeping**: `VACUUM INTO` backup; mark users not seen in **90 days** `dormant` (their scheduled syncs stop; signing in again reactivates them).

A first sync of a 1,500-game library needs about 38 minutes of `appdetails` calls, so the queue drains across about eight runs. Because `Forbid` allows one run at a time, one process-wide Steam rate limiter covers all users.

**Lease and cooldown.** A user sync starts with a conditional `UPDATE sync_state SET status='running', lease_until=now+15m WHERE user_id=? AND (lease_until IS NULL OR lease_until < now)`. It still matters with `Forbid`, because a manual `kubectl create job` runs outside the CronJob's concurrency control. `trigger_sync` refuses with `cooling down` within 10 minutes of a finished sync, and with `already queued` if a request is pending.

**Live calls from the server.** `recently_played` (2 s timeout, falls back to stored data) and the `achievements` on-demand refresh write small rows from the server process. Every other Steam call happens in the job.

**Failure.** A run that raises exits non-zero; Kubernetes records the failed Job and `KubeJobFailed` fires. Per-user errors are stored in `sync_state.error` and shown by `sync_status`; one user's failure doesn't stop the run. The server exposes `player_three_last_successful_sync_timestamp` from the database at scrape time, so "no successful sync in 26 h" alerts without a push gateway.

### External APIs

| API | Use | Auth | Notes |
|---|---|---|---|
| `IPlayerService/GetOwnedGames` | library, playtime, last played | Steam key | official |
| `IPlayerService/GetRecentlyPlayedGames` | live recent play | Steam key | official |
| `ISteamUser/ResolveVanityURL` | `link_steam` | Steam key | official |
| `ISteamUserStats/GetPlayerAchievements`, `GetSchemaForGame`, `GetGlobalAchievementPercentagesForApp` | unlocks per user; definitions and rarity shared | Steam key | unlocks: recent + on demand; definitions once per game; rarity weekly |
| `IStoreBrowseService/GetItems` | tags, Deck, reviews, price, categories | none | **undocumented**; keep behind the adapter |
| `IStoreService/GetTagList` | tag names | Steam key | |
| `store.steampowered.com/api/appdetails` | ESRB/PEGI, descriptors, genres, descriptions | none | about 200 per 5 min |
| IGDB `external_games` + `game_time_to_beats` | time to beat | Twitch client credentials | free |

## 11. Platform seam

`player_three.platforms.base` defines `LibraryProvider` (owned games, recent play, achievements) and `CatalogProvider` (metadata). `platforms.steam` implements both. Domain models, storage and tools use `game_id` and never import Steam code directly.

Each provider declares its **capabilities** (`playtime`, `recent_play`, `achievements`, `live_calls`, `needs_user_credential`). Tools report data a platform can't supply as unknown (`null` plus a reason), never as zero, the same rule as missing time to beat. Steam declares everything except `needs_user_credential`.

Keep the seam this thin. No plugin system, registry or second adapter until a second platform is actually scheduled.

## 12. Other platforms (v2 design notes, not built)

Every platform except Steam needs a **per-user credential** (PSN's NPSSO cookie, Xbox's Microsoft-account OAuth, GOG's Galaxy tokens; Epic is weak and Nintendo isn't viable). The homelab version of Player Two's design:

- **Storage**: encrypted in SQLite (`token_ct`) with a key from a second Kubernetes Secret that only the sync job mounts, using an AEAD with `{user_id, platform}` as associated data, so a ciphertext can't be replayed for another user or platform.
- **Linking off the model path**: a `link_platform` tool returns a single-use, 10-minute URL to one form served by the app, which requires an Authentik sign-in matching the user. The token never passes through a model.
- **Isolation**: only the sync job can decrypt; the server process gets no key and reads only synced data.
- **New invariant S8**: a platform token is decryptable only by the sync job and is never returned by a tool, logged, or sent to a model.

## 13. Non-functional requirements

| Area | Requirement |
|---|---|
| Latency | Tool calls p95 < 500 ms for a 1,500-game library, excluding live Steam calls (the pod is always warm; SQLite is local) |
| Freshness | Library daily; catalog weekly; TTB monthly; achievements ≤ 24 h for recent games |
| Cost | $0 beyond the cluster. Steam and IGDB are free |
| Resources | Requests 50m CPU / 128 Mi, limits 500m / 512 Mi for the app; the job similar. The volume is 2 Gi |
| Security | Invariants S1–S7 covered by tests. Pod security: non-root (uid 10001), `readOnlyRootFilesystem`, all capabilities dropped, `seccompProfile: RuntimeDefault`, `automountServiceAccountToken: false`. Its own namespace; NetworkPolicy denies all ingress except Traefik (and Prometheus to `:9090`), and all egress except DNS, Authentik, and Steam/IGDB on 443 |
| Availability | Single replica: a restart or node drain is a short outage. Accepted for a homelab |
| Operability | Logs in Loki, metrics in Prometheus, alerts through Alertmanager; sync runs visible as Jobs |

## 14. Build and deployment

**This repo (`player-three`)** builds the image:
- `.github/workflows/ci.yml` on every PR: uv sync, ruff, pyright, pytest, schema drift check, `docker build` (no push).
- `.github/workflows/release.yml` on `main` and `v*` tags: build the amd64 image with plain `docker buildx` commands in `run` steps, push to GHCR with `GITHUB_TOKEN` (`packages: write`), and attest provenance with `actions/attest-build-provenance`. Tags: `sha-<short>`, and `vX.Y.Z` plus `latest` on releases.
- Actions: first-party `actions/*` only. No third-party actions; uv is installed with `pip install uv==<pinned>` after `actions/setup-python`.
- The Dockerfile is multi-stage, based on a pinned `python:3.13-slim` digest, runs as uid 10001, and holds no secrets.

**hogwarts** deploys it (all in the hogwarts repo, which has its own CLAUDE.md):
- `charts/player-three/`: a custom chart (Deployment, Service, PVC, CronJob, IngressRoute and middlewares, Certificate if the existing apps use per-app certificates, NetworkPolicies, ServiceMonitor, PrometheusRule), with `player-three-values-defaults.yaml` and `player-three-values-hogwarts.yaml` like the other charts.
- `manifests/argocd/Applications/player-three.yaml`.
- `charts/authentik/blueprints/`: a new blueprint for the provider, application, groups and binding (§5).
- Renovate: pins the image by tag and digest and bumps both.
- The Secret is created by hand once:
  `kubectl -n player-three create secret generic player-three-secrets --from-literal=STEAM_API_KEY=… --from-literal=IGDB_CLIENT_ID=… --from-literal=IGDB_CLIENT_SECRET=…`

## 15. Verification list (open technical questions)

Each is resolved by a test or recorded manual check in the milestone shown, before anything depends on it.

| ID | Question | Milestone |
|---|---|---|
| V1 | All four clients discover Authentik from the protected-resource metadata and complete sign-in with the pre-registered client id. Does any client need the `oauth-authorization-server` fallback? | M1 |
| V2 | Authentik issues `iss = https://auth.wearearobot.com/application/o/player-three/`. The blueprint's `external_host` is `http://`, so check that Traefik passes `X-Forwarded-Proto: https` | M1 |
| V3 | Authentik access tokens are RS256 JWTs signed with the provider's key, with `aud` = client id and a `groups` claim | M1 |
| V4 | Each client accepts a public client without a secret (claude.ai and ChatGPT "own client" options especially); otherwise the provider goes confidential | M1 |
| V5 | Authentik's regex redirect matching accepts the random loopback ports Claude Code and Hermes use | M1 |
| V6 | Python MCP library: the official `mcp` SDK or FastMCP. Must have streamable HTTP in stateless mode, RFC 9728 metadata, a bearer-verification hook, and per-caller `tools/list`. **Resolved: official `mcp` SDK** ([verification.md](verification.md#v6--python-mcp-library-m0)) | M0 |
| V7 | The app pod and a CronJob pod on the same node both mount the Longhorn RWO volume, and SQLite WAL handles a concurrent write from each | M2 |
| V8 | hogwarts' Longhorn has a backup target configured; if not, set one up (TrueNAS) or add Litestream | M2 |
| V9 | Traefik's rate limit keyed on the `Authorization` header works, and the CrowdSec bouncer applies to the route | M1 |
| V10 | IGDB time-to-beat coverage across the library | M4 |
| V11 | `GetItems` age-rating data vs `appdetails` | M3 |
| V12 | CrowdSec doesn't ban Anthropic's or OpenAI's egress IPs for the normal `401` before sign-in, or bursts of tool calls | M1 |

## 16. Decision log

| Date | Decision | Why |
|---|---|---|
| 2026-12-20 | A separate project, Player Three, on hogwarts k3s; Player Two continues on AWS | Mostly cost; a homelab version is a different design, not a deployment option |
| 2026-12-20 | Authentik, one provider for all clients, pre-registered public client | Authentik already runs in hogwarts; one issuer is what discovery needs; no CIMD or DCR in Authentik |
| 2026-12-20 | Authentik only; plain OIDC underneath with values from config | Other providers can't be tested here; the code costs nothing extra to keep generic |
| 2026-12-20 | Role from the `groups` claim; user record auto-created by `(iss, sub)` | Authentik owns who signs in; no user admin tools needed |
| 2026-12-20 | Steam ID in the database via `link_steam` self-link, admin can reassign | The sync job has no token, so a token attribute would sync only after sign-in and wouldn't stop on removal; public-profile data makes ownership proof unnecessary for v1 |
| 2026-12-20 | SQLite (WAL) on Longhorn RWO, no ORM, numbered SQL migrations | One writer, a few MB; filters become SQL; FTS5 for names |
| 2026-12-20 | Sync as a CronJob every 5 min with `Forbid` and node affinity, not an in-process scheduler | Kubernetes owns the schedule, history and alerts; the database is the queue |
| 2026-12-20 | `trigger_sync` queues a request; the app never creates Jobs | No Kubernetes API rights for an internet-facing pod |
| 2026-12-20 | No Docker Compose, no published chart; chart lives in hogwarts | Simplicity; personal use comes first |
| 2026-12-20 | User data deletion is a CLI command, not a tool | Keeps a destructive operation away from models |
| 2026-12-20 | Image built with plain docker commands and first-party actions only | Same supply-chain rule as Player Two |
| 2026-12-20 | Official `mcp` SDK, not FastMCP (V6) | Both met every requirement in the spike; FastMCP is a layer over the same SDK and adds 33 packages and a faster major-version cycle for features we don't use. Its OAuth proxy would make the server issue HS256 tokens and store Authentik's, against §5, S3 and rule 2; reconsider only if a client fails V1 |
| 2026-12-20 | Protected-resource metadata at `/.well-known/oauth-protected-resource/mcp`; admin refusal is "unknown tool", not `403` | RFC 9728 §3.1 path rule; MCP tool calls have no per-tool HTTP status (V6 findings) |
