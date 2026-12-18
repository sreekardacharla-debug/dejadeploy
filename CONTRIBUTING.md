# Contributing to DéjàDeploy

Thanks for wanting to make PR-time incident memory better! This guide keeps contributions fast to review and easy to test.

## Development setup

**Prerequisites:** Python 3.11+ (3.12 recommended), Node.js 22+, and optionally [uv](https://docs.astral.sh/uv/) and Docker.

```bash
git clone https://github.com/sreekardacharla-debug/dejadeploy.git
cd dejadeploy

# Backend (from backend/)
cd backend
pip install -e ".[dev]"          # or: uv sync --extra dev
cd ..

# Frontend
cd frontend
npm ci
cd ..

# Optional env for live runs (tests never need real keys)
cp .env.example .env
```

## Quality gates

Every PR must pass the same checks as CI:

```bash
# Backend (from backend/)
ruff check app tests
pytest -q
python -m app.scripts.eval_accuracy --min-precision 1 --min-recall 1

# Frontend (from frontend/)
npx tsc --noEmit
npm test
npm run build
```

Useful shortcuts from the repo root: `make lint`, `make test`, `make eval`, `make test-frontend`.

## Project layout

| Path | What lives there |
|---|---|
| `backend/app/agents/` | `risk_reviewer` (PR analysis) and `incident_scribe` (postmortem → Hindsight facts) |
| `backend/app/memory/` | Hindsight client wrapper, bank names, retain/recall/reflect writers |
| `backend/app/api/` | FastAPI routers (`prs`, `github`, `incidents`, `memory`, `demo`, `audit`) |
| `backend/app/llm/` | Groq/OpenRouter JSON client with retry, repair, and fallback |
| `backend/app/band_bridge.py` | Band AI room bridge (optional `band` extra) |
| `backend/app/mcp_server.py` | Dependency-free MCP stdio server |
| `backend/tests/` | Pytest suite using an isolated SQLite DB + fake Hindsight client |
| `frontend/src/` | Next.js 14 SRE console (App Router, Tailwind, Recharts, Framer Motion) |
| `data/` | Bundled PayKaro demo dataset + generator |
| `docs/` | Architecture, Hindsight usage, demo script, launch kit |

## Good first issues

Looking for a place to start? These are scoped, useful, and don't require proprietary accounts:

- **Deploy templates:** add a `render.yaml` / `fly.toml` / `railway.json` one-click deploy for `backend/`.
- **MCP client examples:** add a small example script showing `analyze_diff` from a local `git diff`.
- **Org profile presets:** contribute example profiles under `backend/config/orgs/` for common stacks (Kubernetes, Rails, Django, Node).
- **Frontend polish:** empty/loading states, keyboard shortcuts, or mobile layout for `/pr/[n]`.
- **Docs:** a 60-second GIF or asciinema for the README quickstart.
- **Integrations:** Slack/PagerDuty incident ingestion adapters, Jira postmortem sync.

Open an issue first for anything larger than a small fix so we can agree on the approach.

## Pull request checklist

- [ ] Focused change — one feature or fix per PR.
- [ ] Tests added/updated (backend `pytest`, frontend `vitest` where relevant).
- [ ] `ruff check app tests` and `pytest -q` pass locally.
- [ ] `python -m app.scripts.eval_accuracy --min-precision 1 --min-recall 1` still passes.
- [ ] Docs (`README.md`, `docs/`, `.env.example`) updated when behavior or configuration changes.
- [ ] No secrets, `.env` files, or `*.db*` databases committed.

## Commit & PR style

- Conventional commit subjects are appreciated: `feat:`, `fix:`, `docs:`, `test:`, `chore:`.
- Explain **why** in the PR description, and include a verification section (commands run + results).

## Reporting security issues

Please do **not** open a public issue for vulnerabilities — see [SECURITY.md](SECURITY.md).
