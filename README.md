# DéjàDeploy

> **"Every outage teaches your team a lesson — and then they forget it. DéjàDeploy makes sure the same mistake never ships twice."**

DéjàDeploy is a PR-time AI reliability reviewer powered by **Hindsight** memory and **Groq / OpenRouter** LLMs. It remembers past production outages, links each incident back to the code/config change that caused it, and warns engineers before similar mistakes ship again.

---

## Problem → Solution

- **Without Memory:** Generic PR review (*"Looks fine, consider adding unit tests."*).
- **With Hindsight Memory:** *"HIGH RISK. Raises `DB_POOL_MAX` in `payments-service`. Matches `INC-2041` (Diwali sale, 47 min UPI outage) and `INC-1987`. Also raise PgBouncer `max_client_conn`. Suggested reviewer: `@ravi.k`. Avoid Friday evening deploy."*

---

## Architecture

```mermaid
flowchart LR
    GH[GitHub PR] -->|Action: git diff| API[FastAPI Backend]
    UI[Next.js SRE Console] <-->|REST + SSE| API
    API <-->|retain / recall / reflect / mental models| HS[(Hindsight Cloud)]
    API -->|JSON + repair + fallback| LLM[Groq / OpenRouter]
    API <-->|analyses & feedback| DB[(SQLite)]
    PM[Postmortem MD] -->|Incident Scribe| HS
```

See [docs/architecture.md](docs/architecture.md) for full details.

---

## How Hindsight Memory Is Used

1. **Multi-bank topology:** Per-service banks (`<org>-svc-<service>`), an org-wide pattern bank (`<org>-org`), and a reviewer feedback bank (`<org>-feedback`).
2. **Retain:** Synthetic & live postmortems, deploy outcomes, config commits, agent experiences, and human feedback verdicts are retained with idempotent `document_id`s.
3. **Recall:** Parallel fan-out queries across config keys, changed files, incident resolvers, deploy-window outcomes, and feedback overrides.
4. **Reflect & Mental Models:** `areflect` synthesizes pre-merge opinions; 3 mental models per service (`What breaks it`, `Go-to people`, `Safe deploy windows`) power `/services/[id]`.
5. **Memory OFF Baseline:** Toggling `Memory OFF` bypasses Hindsight without deleting data for live before/after comparison. Scoring uses **one fixed formula in every mode** — 60% LLM score + 40% deterministic score, with no artificial caps or floors — and the response exposes a `score_breakdown` (including per-service details for multi-service PRs) so results are auditable.

See [docs/hindsight-usage.md](docs/hindsight-usage.md) for the complete specification.

---

## Production Hardening

Built in and configurable through `.env`:

- **Authentication:** `POST /analyze` requires `DEJADEPLOY_WEBHOOK_TOKEN` and fails closed (`503`) when it is unset or left as `replace_me`; comparisons are constant-time. Setting `DEJADEPLOY_ADMIN_TOKEN` protects every console/API route except `/health` and `/analyze` via the `X-DejaDeploy-Token` header (read-only GETs also accept a `token` query parameter for browser `EventSource`). With no auth configured the API runs in local demo mode and logs a warning.
- **Multi-tenant org isolation:** Set `DEJADEPLOY_ORG_TOKENS=acme:tok1,globex:tok2` to serve multiple organizations from one deployment. Each token is bound to an org profile (`backend/config/orgs/<org>.yaml`), dataset directory (`data/<org>/`), Hindsight bank prefix (`<org>-svc-*`, `<org>-org`, `<org>-feedback`), and audit-log org. Tokens cannot switch orgs via headers.
- **SSO / OIDC & RBAC:** Configure `DEJADEPLOY_OIDC_ISSUER`, `DEJADEPLOY_OIDC_AUDIENCE`, `DEJADEPLOY_OIDC_JWKS_URL`, `DEJADEPLOY_OIDC_ROLES_CLAIM`, `DEJADEPLOY_OIDC_ADMIN_ROLE`. Console routes then accept `Authorization: Bearer <jwt>` from Auth0/Keycloak/Entra ID (JWKS verified, expiry/audience/issuer checked) only when the token carries the admin role.
- **Audit trail:** State-changing requests (`POST`/`PUT`/`PATCH`/`DELETE`) and `401`/`403` responses are written to the `audit_log` table (org, actor, method, path, status, duration, client IP). Query via admin-protected `GET /audit`. Disable with `DEJADEPLOY_AUDIT_ENABLED=false`.
- **Demo isolation:** Set `DEJADEPLOY_DEMO_ENABLED=false` on shared deployments to disable `/demo/replay` and `/demo/reset`.
- **Rate limiting & body limits:** Per-IP sliding-window limiter (`RATE_LIMIT_PER_MINUTE`, default 120/min) with optional shared Redis backend (`REDIS_URL`, install `.[redis]`, `docker compose --profile redis up`), `MAX_REQUEST_BYTES` cap (default 2 MB), and baseline security headers. Falls back to the in-process limiter if Redis is unreachable.
- **CORS:** Restricted to `FRONTEND_URL` + `DEJADEPLOY_CORS_ORIGINS` (comma-separated).
- **Org profiles instead of hardcoded PayKaro logic:** Services, routing keywords, high-risk config keys, remediation hints, feedback safeguards, key safeguards, and risky deploy windows are defined in [`backend/config/orgs/<org>.yaml`](backend/config/orgs/example.yaml). Copy `example.yaml` to `<your-org>.yaml` and set `DEJADEPLOY_ORG=<your-org>`.
- **Docker:** Production images run as non-root, install only runtime dependencies, run Alembic migrations on startup, build the frontend with Next.js standalone output, and expose healthchecks (`docker compose up --build`). SQLite lives in the `./data` volume; set `DEJADEPLOY_DATABASE_URL=postgresql+psycopg://...` and install the `postgres` extra for Postgres.
- **Migrations:** Alembic is configured in [`backend/migrations/`](backend/migrations/). Run `make migrate` (or `python -m app.db_migrate`); legacy pre-Alembic SQLite databases are automatically stamped at the baseline revision and upgraded (creating `audit_log`).
- **Secrets:** Prefer mounted secret files via `DEJADEPLOY_ADMIN_TOKEN_FILE`, `DEJADEPLOY_WEBHOOK_TOKEN_FILE`, `HINDSIGHT_API_KEY_FILE`, `GROQ_API_KEY_FILE`, `OPENROUTER_API_KEY_FILE` instead of plain `.env` values.
- **Observability:** Every response carries `X-Request-ID` and `X-Response-Time-Ms`; `GET /metrics` exposes Prometheus counters/histograms (`http_requests_total`, `http_request_duration_seconds_*`; admin-protected when auth is enabled). Logs are scrubbed by a secret-redaction filter (API keys, bearer tokens, `token=`/`api_key=` patterns).
- **CI & tests:** `.github/workflows/ci.yml` runs Ruff + pytest + the accuracy benchmark gate on the backend and `tsc --noEmit` + Vitest unit tests + `next build` on the frontend for every push/PR.
- **Accuracy benchmark:** `make eval` (or `python -m app.scripts.eval_accuracy --min-precision 1 --min-recall 1`) runs the offline golden benchmark ([`backend/config/eval/paykaro_golden.json`](backend/config/eval/paykaro_golden.json)) covering incident retrieval precision/recall, active-warning precision/recall, risky-window score separation, and feedback-safeguard suppression. It evaluates the deterministic/retrieval pipeline; live LLM quality is covered separately.
- **Database resilience:** SQLite runs in WAL mode with a busy timeout; non-SQLite engines use connection pre-ping.
- **Live verification:** `DEJADEPLOY_LIVE_TEST=1 pytest -q tests/test_live_integration.py` with real keys checks Hindsight reachability and live LLM JSON output (skipped by default).

---

## Quickstart

### 1. Configure `.env`
Copy `.env.example` to `.env` and fill in your credentials:
- **Hindsight Cloud:** Get an API key from [ui.hindsight.vectorize.io](https://ui.hindsight.vectorize.io) (Connect page; promo code `MEMHACK1218` in Billing).
- **LLM:** Add `GROQ_API_KEY` (`openai/gpt-oss-120b`, fallback `qwen/qwen3-32b`) or `OPENROUTER_API_KEY`.

### 2. Generate Synthetic Data & Run
```bash
make data
make dev-backend   # Terminal 1 (http://localhost:8000)
make dev-frontend  # Terminal 2 (http://localhost:3000)
```

### 3. Run Tests
```bash
make test          # backend pytest
make lint          # ruff
make test-frontend # tsc + next build
```

---

## GitHub Action Setup & Real-World Usage (Step-by-Step for Your Own Repos)

Anyone can adopt DéjàDeploy for their own personal project, startup, or engineering team in 6 steps:

### Step 1 — Deploy or Run the DéjàDeploy Server
1. Clone this repository and copy `.env.example` to `.env`.
2. Set your own organization name and webhook secret in `.env`:
   ```env
   HINDSIGHT_API_URL=https://api.hindsight.ai
   HINDSIGHT_API_KEY=<your-hindsight-key>
   GROQ_API_KEY=<your-groq-key>            # or OPENROUTER_API_KEY
   DEJADEPLOY_ORG=yourcompany              # isolates banks: yourcompany-svc-*, yourcompany-org, yourcompany-feedback
   DEJADEPLOY_WEBHOOK_TOKEN=<strong-random-token>
   DEJADEPLOY_ADMIN_TOKEN=<another-strong-random-token>   # protects console/API endpoints
   DEJADEPLOY_DEMO_ENABLED=false                          # disable demo replay/reset in production
   ```
3. Run locally (`make dev-backend` + `make dev-frontend`, or `docker compose up --build`) and expose port `8000` via `ngrok http 8000` — or deploy [`backend/`](backend/) to Render, Railway, Fly.io, or AWS ECS (Dockerfile runs as non-root and includes a healthcheck). Verify `HINDSIGHT_API_URL` matches the URL shown on your Hindsight Connect page (some accounts use `https://api.hindsight.vectorize.io`).

### Step 2 — Register Your Own Services (Profile File, No Code Changes)
- Copy [`backend/config/orgs/example.yaml`](backend/config/orgs/example.yaml) to `backend/config/orgs/<your-org>.yaml` and set `DEJADEPLOY_ORG=<your-org>`.
- Edit `services` (service → path/config keywords), `high_risk_keys`, `key_fixes`, `feedback_safeguards`, `key_safeguards`, and `risky_deploy_windows` in that YAML file. Diffs are routed to service memory banks automatically.
- If you have no `data/<your-org>/` dataset yet, the bundled PayKaro demo dataset is used for the UI until you add one.

### Step 3 — Seed Your Past Outages & Postmortems (Day-1 Memory)
Open **`http://localhost:3000/incidents`** (or call `POST /incidents`) and paste your team's existing Markdown postmortems:
```markdown
# INC-101: Database pool exhaustion during traffic spike
- **Severity:** SEV1
- **Service:** `payments-service`
- **Resolved By:** `@your.handle`

## Root Cause
Raised `DB_POOL_MAX` without updating PgBouncer `max_client_conn`.

## Resolution
Increased PgBouncer `max_client_conn` proportionally and rolled back Friday deploy.
```
**Incident Scribe** extracts structured facts and retains them into Hindsight immediately so every future PR knows your history from Day 1.

### Step 4 — Connect Any GitHub Repository
1. Copy [`.github/workflows/dejadeploy.yml`](.github/workflows/dejadeploy.yml) into `.github/workflows/dejadeploy.yml` in your target GitHub repository.
2. In your repo's **Settings → Secrets and variables → Actions**, add two secrets:
   - `DEJADEPLOY_PUBLIC_URL` — your hosted backend URL (e.g. `https://<your-id>.ngrok-free.app` or `https://dejadeploy.yourcompany.com`)
   - `DEJADEPLOY_WEBHOOK_TOKEN` — matching `DEJADEPLOY_WEBHOOK_TOKEN` in `.env`
3. Open a pull request — the workflow runs `git diff origin/${{ github.base_ref }}...HEAD`, calls `POST /analyze`, and posts/updates a single PR review comment with the risk badge, warnings, suggested fixes, similar past incidents, `@suggested_reviewers`, and deploy-window advice.

### Step 5 — Check Local Uncommitted Changes Before `git push` (CLI)
From any local git repo on your machine, send your `git diff` directly to `POST /analyze`:
```bash
curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -H "X-DejaDeploy-Token: <your-token>" \
  -d "$(jq -n --arg diff "$(git diff)" '{pr_number: 1, title: "Local pre-push check", author: "dev", unified_diff: $diff, memory_enabled: true}')"
```

### Step 6 — Close the Continuous Learning Loop
- **Suppress false positives:** When a warning doesn't apply (e.g., a new safeguard was added), click **Not relevant** in the UI (`/pr/[n]`) or `POST /analyses/{id}/feedback` with your reason so Hindsight stops repeating it.
- **Feed new outages back in:** Paste every new production postmortem into `/incidents` right after mitigation.
- **Weekly SRE review:** Inspect **`/services/<service>`** to review Hindsight's synthesized **Mental Models** (*What breaks it*, *Go-to people*, *Safe deploy windows*) and monthly incident trends.

### Step 7 — Ask DéjàDeploy from a Band Room (optional)
DéjàDeploy can join a [Band](https://band.ai) room as an SRE agent and answer `@mentions` with a live risk verdict:

1. Install the optional SDK extra: `cd backend && pip install -e ".[band]"` (or `uv sync --extra band`).
2. Add `BAND_AGENT_ID` and `BAND_API_KEY` (from your Band agent) plus `BACKEND_URL`, `DEJADEPLOY_ADMIN_TOKEN` / `DEJADEPLOY_WEBHOOK_TOKEN` to `.env`.
3. Start the bridge from `backend/`:
   ```bash
   python -m app.band_bridge
   ```
4. In Band, add the agent to a room and mention it: `@DejaDeploy SRE review PR #412`. The bridge calls `POST /prs/412/analyze` and posts the risk level, score, top warnings, similar incidents, suggested reviewers, and deploy-window advice back into the room.

The bridge's core logic (`extract_pr_number`, `format_verdict_message`, `handle_message`) is pure Python and covered by `backend/tests/test_band_bridge.py`; importing it never requires the `band` SDK.

---

## Demo & Video Guide

- Click-by-click 7-scene walkthrough: [docs/demo-script.md](docs/demo-script.md)
- Complete demo & recording guide (with plain-English glossary & deep examples): [VIDEO_STEPS.md](VIDEO_STEPS.md)

---

## Tech Stack & Future Roadmap

- **Stack:** Python 3.12, FastAPI, SQLModel/SQLite (Postgres optional), `hindsight-client`, Groq / OpenRouter, Next.js 14 (App Router, standalone output), Tailwind CSS, Recharts, Framer Motion, GitHub Actions.
- **Integrations:** GitHub Actions PR review workflow, Prometheus `/metrics`, Band AI room bridge (`backend/app/band_bridge.py`, optional `band` extra).
- **Roadmap:** PagerDuty/Slack live incident ingestion, Jira postmortem sync, Datadog/Grafana SLO correlation, and multi-repo dependency graphs.
