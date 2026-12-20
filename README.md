# Player Three

Ask your AI about your game library: a remote MCP server for your game library built for homelabs. It runs on a k3s cluster with Authentik sign-in, SQLite storage and a CronJob sync (Steam first).

Status: design in review; no code yet. Start with:

- [Architecture proposal](https://claude.ai/artifact/WgS8qa4Hgt5UivmcdX33nm) (built from `docs/proposal/`)
- [`docs/spec.md`](docs/spec.md): requirements, design, security invariants, verification list
- [`docs/plan.md`](docs/plan.md): milestones M0 to M5
- [`CLAUDE.md`](CLAUDE.md): rules for working in this repo

This repo builds the container image. The Helm chart, Argo CD Application and Authentik blueprint live in the hogwarts repo.

Rebuild the diagrams and proposal page:

```bash
python3 docs/diagrams/src/build.py
python3 docs/proposal/build_page.py
```
