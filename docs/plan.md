# Player Three — implementation plan

Companion to [spec.md](spec.md). Work in milestone order. Each milestone ends with something **working end to end**; nothing is merged as a stub that pretends to work. Tick boxes as work lands, and record any changed decision in the spec's decision log.

Work happens in two repos: **player-three** (code, image) and **hogwarts** (chart, Argo CD app, Authentik blueprint). Each hogwarts item is a hogwarts PR, following that repo's own CLAUDE.md.

## M0 — Bootstrap

Goal: a tested, empty app that builds an image on GHCR.

- [x] `pyproject.toml` (uv, Python 3.13), `ruff`, `pyright`, `pytest`; package `src/player_three/`
- [x] CLI entry point `player-three` with `serve` (answers `/healthz`) and `migrate` (creates the database and `schema_version`); `sync` and `users` arrive in M2, not as placeholders
- [x] **V6** spike: pick the MCP library (official `mcp` SDK vs FastMCP) against streamable HTTP stateless mode, RFC 9728 metadata, a bearer-verification hook and per-caller `tools/list`; record in `docs/verification.md` → official `mcp` SDK
- [x] Dockerfile: multi-stage, pinned `python:3.13-slim` digest, uid 10001, no secrets
- [x] `.github/workflows/ci.yml`: uv sync, ruff, pyright, pytest, schema drift check, `docker build`
- [x] `.github/workflows/release.yml`: build and push `ghcr.io/jimsantora/player-three` on `main` and `v*` tags with `docker buildx` in `run` steps; `actions/attest-build-provenance`; first-party actions only
- [ ] Branch protection on `main` (PRs required, CI must pass)

Exit: a merged PR publishes an image that answers `/healthz`.

## M1 — Trust chain tracer bullet

Goal: prove sign-in and token validation end to end from all four clients with one real tool, before any Steam code exists.

**hogwarts:**
- [ ] Authentik blueprint: OAuth2/OpenID provider `player-three` (public, PKCE, RSA signing key, per-provider issuer, access 15 min, refresh 30 days, scopes `openid profile offline_access`), redirect URIs (claude.ai strict, ChatGPT strict, loopback regex), application, groups `player-three-users` and `player-three-admins`, group binding; add jsantora to both groups
- [ ] **V2** check the issuer is `https://…`; fix `X-Forwarded-Proto` / `external_host` if not
- [ ] `charts/player-three/`: namespace, Deployment (1 replica, `Recreate`, init container `migrate`, security context per spec §13), Service, PVC (Longhorn RWO, 2 Gi), IngressRoute + certificate for `player-three.wearearobot.com`, CrowdSec and rate-limit middlewares, NetworkPolicies (ingress from Traefik and Prometheus only; egress DNS, Authentik, 443)
- [ ] `manifests/argocd/Applications/player-three.yaml`; Renovate rule for the image
- [ ] Create the `player-three-secrets` Secret by hand (placeholder IGDB values are fine until M4; the Steam key is real)

**player-three:**
- [ ] SQLite connection setup (WAL, `busy_timeout`, `foreign_keys`), migration runner, migration `0001` with `users` (the runner and `schema_version` exist since M0)
- [ ] Auth layer: protected-resource metadata, `401` + `WWW-Authenticate`, JWKS fetch and cache (refresh on unknown `kid`), checks 1–6 from spec §5, user upsert by `(iss, sub)`, role from `groups`
- [ ] Tools `whoami` and `sync_status` (real "no syncs yet" state); admin tools hidden from players in `tools/list`
- [ ] Tool schemas generated from Pydantic (`scripts/gen_tool_schemas.py`)
- [ ] Structured JSON logging with a filter that drops `Authorization` from anything logged
- [ ] Connect **Claude Code, Claude Desktop/claude.ai, ChatGPT, Hermes Agent**; document each setup in `docs/clients.md`

Verification (each a test or a recorded manual check in `docs/verification.md`):
- [ ] **V1** all four clients sign in and list tools; note whether any needed the `oauth-authorization-server` fallback (build it only then)
- [ ] **V3** decode a real access token: RS256, `aud` = client id, `groups` present
- [ ] **V4** public client accepted by every client, or switch to confidential
- [ ] **V5** loopback regex works for Claude Code and Hermes
- [ ] **V9** rate limit by `Authorization` returns `429` past 60/min; CrowdSec bouncer is on the route
- [ ] **V12** watch CrowdSec decisions during client sign-in and a burst of calls
- [ ] **S1** schema test: no data-reading tool input has a user or Steam ID field
- [ ] **S2** unit tests with locally signed JWTs: missing, malformed, expired, `nbf` in the future, wrong key, `alg: none`, HS256, `http://` issuer, wrong `aud`, missing group → all refused
- [ ] **S3** test that logs and metrics never contain the bearer token
- [ ] **S4** a second test account in `player-three-users` only can't see or call `sync_status`
- [ ] **S7** `kubectl auth can-i` as the pod's service account: nothing; NetworkPolicy blocks egress to a LAN host

Exit: `whoami` works from all four clients; every M1 check is recorded.

## M2 — Library data

Goal: a real library in SQLite, synced by the CronJob, with the first useful tools.

- [ ] Domain models (`core/`), platform protocols with capability flags (`platforms/base.py`), Steam adapter (`platforms/steam/`) with recorded-fixture tests
- [ ] Migrations for `linked_accounts` (unique `(platform, account_id)`), `library`, `playtime_snapshots`, `sync_state`, `sync_requests`, `job_runs`
- [ ] Repository layer (`store/`): every user-data function takes `user_id`; no query without it
- [ ] `link_steam` (Steam ID, profile URL or vanity via `ResolveVanityURL`; unlink; queues a first sync)
- [ ] `sync --due`: requested syncs, then due syncs; per-user lease; time budget; per-user errors in `sync_state`; non-zero exit on a run-level failure
- [ ] hogwarts chart: CronJob (`*/5`, `Forbid`, `startingDeadlineSeconds: 240`, `activeDeadlineSeconds: 600`, history 3/3, time zone, required pod affinity to the app's pods by hostname, same PVC, same security context)
- [ ] Admin tools: `list_users`, `set_user_link`, `trigger_sync` (queued / already queued / cooling down); `sync_status` reads real state
- [ ] Player tools: `get_game` (library fields and name only until M3), `recently_played` (live, 2 s timeout, fallback)
- [ ] CLI `users list` and `users delete <id>` (deletes all of a user's rows in one transaction)
- [ ] **V7** app and job pods on the same node share the volume; concurrent writes from both under WAL succeed
- [ ] **V8** Longhorn backup target exists and a recurring backup job covers the volume; daily `VACUUM INTO` with 7 kept
- [ ] **S5** isolation test with two seeded users across every tool
- [ ] **S6** linking a Steam account already linked to another user is refused by the database
- [ ] Tests: two `trigger_sync` calls queue one request; a manual job and the CronJob never sync one user at once (lease); a capability a provider lacks comes back unknown, never zero

Exit: the CronJob keeps jsantora's library current; `recently_played` and `get_game` answer from Claude.

## M3 — Catalog enrichment and search

Goal: the core experience: filter and explore the library.

- [ ] Migrations for `games`, `game_genres`, `game_categories`, `game_tags`, `tags`, `games_fts`, `catalog_queue`
- [ ] Catalog step in `sync --due`: drain the queue (about 180 `appdetails` per run), `GetItems` batches weekly, `GetTagList`; one process-wide Steam rate limiter
- [ ] Test: a 1,500-game first sync completes across runs without exceeding the rate limit
- [ ] `search_library` with every filter in the spec, cursor pagination, compact rows; indexes for the common filters
- [ ] `list_facets`, `library_stats` (including value), full `get_game`
- [ ] Age filter: ESRB/PEGI ordering plus descriptor exclusion
- [ ] **V11** decide the age-rating source
- [ ] Latency: p95 < 500 ms for every tool on a 1,500-game library

Exit: "unplayed co-op games Verified on Deck, rated for a 10-year-old" works from Claude and ChatGPT.

## M4 — Time to beat, achievements, history

- [ ] IGDB client (Twitch client credentials), `external_games` mapping, `game_time_to_beats`; monthly refresh
- [ ] **V10** record TTB coverage; filters treat missing TTB as unknown, never zero
- [ ] Migrations for `achievement_defs`, `achievement_unlocks`, `achievement_fetches`
- [ ] Achievement definitions and global rarity once per game (schema once, rarity weekly); per-user unlocks for games played in 14 days during sync; on-demand refresh in `achievements` if older than 24 h
- [ ] Test: two users owning the same game share one set of definitions and have independent unlocks
- [ ] `playtime_history` over snapshots (day/week/month, top movers)
- [ ] TTB filters and sorts in `search_library`

Exit: "something I can finish this weekend" and "what did I play most in March" both work.

## M5 — Hardening and launch

- [ ] `/metrics`: request counts and latency by tool, auth failures by reason, `player_three_last_successful_sync_timestamp`, catalog backlog
- [ ] hogwarts: ServiceMonitor and PrometheusRule (sync job failed, no successful sync in 26 h, restarts, 5xx rate); a Grafana dashboard only if wanted
- [ ] Dormancy: users unseen for 90 days stop syncing; signing in reactivates
- [ ] Restore drill: restore the volume from a Longhorn backup into a scratch namespace and open the database
- [ ] Security review against S1–S7; check the image for vulnerabilities; confirm pod security settings in the running pod
- [ ] `README.md`: what it is, how hogwarts deploys it, Authentik setup, the Secret, client setup
- [ ] Remove the old "Steam Librarian" connector from claude.ai (the local simple-steam-mcp)

Exit: the owner uses Player Three daily from all four clients; alerts fire in a test; a restore has been done once.

## v2 backlog (not scheduled)

- Friends: library overlap, co-op with friends (the multi-user data already supports it)
- Wishlist and sale awareness
- "Sign in through Steam" to prove Steam ID ownership
- A second platform behind the seam (spec §12): encrypted `token_ct`, `link_platform` and its one-form page, invariant S8 test; PlayStation or GOG first
- Cross-platform grouping of one game by `igdb_id`
