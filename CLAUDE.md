# CLAUDE.md

Guidance for Claude Code in this repository.

## What this is

Player Three is a remote MCP server for questions about a person's game library (Steam in v1). It runs on the owner's **hogwarts** k3s cluster, authenticates with **Authentik**, stores data in **SQLite**, and syncs from a Kubernetes **CronJob**. This repo holds the code and builds the image; the Helm chart, Argo CD Application and Authentik blueprint live in the **hogwarts** repo. Read `docs/spec.md` before changing behavior and `docs/plan.md` to see which milestone is in progress.

It is the homelab sibling of Player Two (`jimsantora/player-two`, AWS). The projects share ideas, not code; don't import from or copy infrastructure out of it.

## Rules that are not negotiable

1. **Identity comes only from the verified token.** The auth layer hands each tool handler the caller's user id and role. No tool that reads data may take a user id or Steam ID for the caller's own data. `set_user_link` (admin) is the only tool that takes another user's id. (Spec §5, S1.)
2. **Validate tokens strictly, with a library.** Signature against the issuer's JWKS with the key's own algorithm only; exact `iss` (https); `aud` = client id; `exp`/`nbf`; group membership. Never accept `alg: none` or HMAC. Never hand-parse a JWT. (S2.)
3. **The token goes nowhere.** Never log it, store it, put it in a metric label, or send it to Steam, IGDB or anyone else. (S3.)
4. **Every user-data query is keyed by the caller's user id.** Repository functions take `user_id` as a required argument; no query on user tables omits it. (S5.)
5. **No stubs or mocks presented as working.** A tool either does the real thing or does not exist yet. Tests may use recorded fixtures; production code may not fake results. (This is what sank `game-djinn`.)
6. **Tools only.** No MCP resources, prompts, sampling, elicitation or completions.
7. **No server-side natural-language parsing or recommendation scoring.** Tools take typed parameters and return structured data; the calling model does the reasoning.
8. **Steam stays behind the platform seam.** Only `src/player_three/platforms/steam/` imports Steam specifics. Everything else uses `game_id` (`steam:620`) and `linked_accounts`, never a `steam_id` column elsewhere. Providers declare capabilities; data a platform can't supply is unknown, never zero. Don't build a second adapter or plugin system until a second platform is scheduled (spec §12).
9. **Tool schemas are generated, never hand-edited.** Change the Pydantic models in `src/player_three/tools/`, then run `scripts/gen_tool_schemas.py`. CI fails on drift.
10. **Keep the tool count small** (13 now). Before adding a tool, check whether it is a filter on `search_library`. Destructive operations (deleting a user's data) are CLI commands, not tools.
11. **The server never talks to the Kubernetes API** and never starts Jobs. `trigger_sync` writes a `sync_requests` row; the CronJob picks it up.
12. **SQLite discipline.** WAL mode, `busy_timeout`, short write transactions, schema changes only as new numbered files in `store/migrations/` (never edit an applied one). The volume must be a local block filesystem (Longhorn), never NFS, and `ReadWriteOnce`, never `ReadWriteOncePod`.
13. **Authentik only, but generic code.** Issuer, client id, group names and the groups claim come from config. Don't add provider-specific code paths, and don't add support for other providers or opaque tokens.

## Layout

```
src/player_three/
  core/            domain models (Pydantic), platform-agnostic
  platforms/       base.py protocols; steam/ adapter
  enrich/          igdb.py
  store/           SQLite repository; migrations/NNNN_*.sql
  auth/            JWT verification, JWKS cache, protected-resource metadata
  tools/           tool handlers + Pydantic input/output models + registry
  sync/            `sync --due`: requests, due users, catalog queue, housekeeping
  cli.py           serve | sync --due | migrate | users …
scripts/           gen_tool_schemas.py
tests/             unit, contract (schema), security invariant tests, recorded fixtures
docs/              spec.md, plan.md, clients.md, verification.md, proposal/, diagrams/
Dockerfile
```

## Commands

```bash
uv sync                                   # install (uv: official installer, never brew on this Mac)
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run pytest
uv run python scripts/gen_tool_schemas.py # regenerate build/tool_schemas.json
uv run player-three migrate --db ./dev.db
uv run player-three serve --db ./dev.db   # local run; needs P3_ISSUER, P3_CLIENT_ID
docker build -t player-three:dev .
```

Diagrams and the proposal page: `python3 docs/diagrams/src/build.py && python3 docs/proposal/build_page.py`.

## Deployment facts

- Image: `ghcr.io/jimsantora/player-three`, amd64, built by `.github/workflows/release.yml` on `main` and `v*` tags. Renovate in hogwarts bumps the tag and digest.
- Chart: hogwarts `charts/player-three/` (`player-three-values-defaults.yaml`, `player-three-values-hogwarts.yaml`); Argo CD Application in hogwarts `manifests/argocd/Applications/`. Changes to Kubernetes objects are hogwarts PRs.
- Authentik: provider `player-three` declared in a hogwarts blueprint (`charts/authentik/blueprints/`). Issuer `https://auth.wearearobot.com/application/o/player-three/`.
- Secrets: Kubernetes Secret `player-three-secrets` in namespace `player-three`, **created by hand**, keys `STEAM_API_KEY`, `IGDB_CLIENT_ID`, `IGDB_CLIENT_SECRET`. Never put secret values in this repo, hogwarts, values files or tests.
- Public URL: `https://player-three.wearearobot.com/mcp`. Router forwards 80/443 to MetalLB → Traefik (80 redirects to 443).
- Don't apply anything to the cluster or change Authentik directly; hogwarts changes go through hogwarts PRs and Argo CD unless the owner asks.
- GitHub Actions: first-party `actions/*` only. Build and push the image with `docker` commands in `run` steps. Install uv with `pip install uv==<pinned>`.

## Model use

- **Sonnet 5.5** for routine implementation (tools, migrations, tests, chart changes) and for subagents.
- **Opus 5.5** for design changes, security work (the auth layer, invariants S1–S7) and reviews.
- Subagents that search or read run at **low effort**. Spawn one only for a wide search, never to read a single known file.
- Keep this file short: it loads on every turn. Details belong in `docs/spec.md`, which is read only when needed.
- One milestone per session or PR, so the context doesn't fill with unrelated work.

## Working style

- Work milestone by milestone from `docs/plan.md`; tick its checkboxes in the same PR as the work.
- When a verification item (V1–V12) is resolved, record the result in `docs/verification.md` and update the spec if the answer changes the design.
- Security invariants S1–S7 each need a test. Don't weaken one to make another test pass.
- Token tests use JWTs signed locally with test keys; never a real Authentik token in a fixture.
- External Steam/IGDB calls are tested with recorded fixtures, never live in CI.
- Keep `docs/spec.md`'s decision log current when a decision changes.
