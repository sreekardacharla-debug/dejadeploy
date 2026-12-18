<div align="center">

<img src="docs/assets/banner.svg" alt="DéjàDeploy — PR-time AI reliability reviewer powered by Hindsight memory" width="100%" />

# DéjàDeploy

**Your team's incident memory, wired into every pull request.**

[![CI](https://github.com/sreekardacharla-debug/dejadeploy/actions/workflows/ci.yml/badge.svg)](https://github.com/sreekardacharla-debug/dejadeploy/actions/workflows/ci.yml)
[![Live demo](https://img.shields.io/badge/Live%20demo-try%20it%20now-7c5cff.svg)](https://paintball-arrivals-carries-pharmaceutical.trycloudflare.com)
[![Deploy to Render](https://img.shields.io/badge/Deploy%20to%20Render-on%20render.com-blue.svg)](https://render.com/deploy?repo=https://github.com/sreekardacharla-debug/dejadeploy)
[![License: MIT](https://img.shields.io/badge/License-MIT-3da639.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](backend/pyproject.toml)
[![Next.js 14](https://img.shields.io/badge/Next.js-14-000000?logo=nextdotjs&logoColor=white)](frontend/package.json)
[![MCP ready](https://img.shields.io/badge/MCP-ready-7c5cff.svg)](#-use-from-claude-desktop--cursor--any-mcp-client)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

> *"Every outage teaches your team a lesson — and then they forget it. DéjàDeploy makes sure the same mistake never ships twice."*

### [▶️ Try the live demo →](https://paintball-arrivals-carries-pharmaceutical.trycloudflare.com)

<sub>Hosted on a temporary Cloudflare tunnel with a pre-seeded PayKaro dataset (4 demo PRs, 25 incidents, 4,820+ Hindsight memories). If the instance is offline, run it locally in 2 minutes with `docker compose up --build` — or <a href="https://render.com/deploy?repo=https://github.com/sreekardacharla-debug/dejadeploy">deploy your own on Render</a> for a permanent link.</sub>

[Quickstart](#-quickstart-2-minutes) · [How it works](#-how-it-works) · [GitHub Action](#-adopt-in-your-own-repo-5-minutes) · [MCP](#-use-from-claude-desktop--cursor--any-mcp-client) · [Band AI](#-ask-déjàdeploy-from-a-band-room-optional) · [Contributing](CONTRIBUTING.md)

</div>

---

## Why DéjàDeploy?

Generic AI code review says *"Looks fine, consider adding unit tests."*

DéjàDeploy remembers your **past production outages**, links each one to the code/config change that caused it, and warns engineers **before a similar mistake ships again**:

> **CRITICAL 95/100 — raises `DB_POOL_MAX` in `payments-service`.**
> Matches `INC-2041` (Diwali sale, 47 min UPI outage) and `INC-1987`.
> Also raise PgBouncer `max_client_conn`. Suggested reviewer: `@ravi.k`. Avoid Friday evening deploy.

### Memory ON vs Memory OFF (bundled demo)

| Pull request | Memory OFF | Memory ON | What changed |
|---|---|---|---|
| **PR #412** — `DB_POOL_MAX` bump | MEDIUM · 36/100 | **CRITICAL · 95/100** | Recalled `INC-2041` + `INC-1987`, flagged PgBouncer, suggested `@ravi.k`, blocked Friday deploy |
| **PR #415** — new pool safeguard | HIGH · 74/100 | **LOW · 26/100** — *suppressed by feedback* | Human feedback taught Hindsight the warning is no longer relevant |

One scoring formula in every mode (`score_breakdown` exposed, no hidden caps) so the before/after comparison is honest and auditable.

<table>
<tr>
<td width="50%"><img src="docs/assets/screenshot-pr-review.png" alt="PR risk review screen" /></td>
<td width="50%"><img src="docs/assets/screenshot-why-evidence.png" alt="Why: Hindsight evidence for a warning" /></td>
</tr>
<tr>
<td align="center"><sub>PR risk review with recall + feedback</sub></td>
<td align="center"><sub>Every warning cites its Hindsight evidence</sub></td>
</tr>
<tr>
<td><img src="docs/assets/screenshot-memory-off.png" alt="Memory OFF baseline" /></td>
<td><img src="docs/assets/screenshot-memory-on.png" alt="Memory ON analysis" /></td>
</tr>
<tr>
<td align="center"><sub>Memory OFF — generic review</sub></td>
<td align="center"><sub>Memory ON — incident-aware verdict</sub></td>
</tr>
</table>

---

## ⭐ Star this repo if…

- You run production systems and want **PR-time incident memory** instead of another generic linter.
- You're building with **Hindsight / long-term agent memory** and want a real, tested reference architecture.
- You want a **one-file GitHub Action** that comments incident-aware risk verdicts on pull requests.
- You want to use DéjàDeploy from **Claude Desktop / Cursor via MCP** or **Band AI rooms**.
- You like **honest AI evals** (deterministic + LLM scoring breakdown, golden benchmark gate in CI).

Stars help other engineers find the project — and there is a clear [good-first-issue](CONTRIBUTING.md#good-first-issues) path if you want to contribute.

---

## ✨ What it does

| | |
|---|---|
| **🧠 Hindsight incident memory** | Per-service banks (`<org>-svc-<service>`), an org pattern bank, and a reviewer-feedback bank. Retain, recall, reflect, and 3 mental models per service. |
| **🔍 PR-time risk verdict** | Risk level + score, warnings with evidence, suggested fixes, similar past incidents, `@suggested_reviewers`, and deploy-window advice. |
| **🔁 Continuous learning loop** | "Not relevant" feedback suppresses false positives in Hindsight. New postmortems pasted into `/incidents` are structured by **Incident Scribe** and remembered immediately. |
| **⚖️ Memory OFF baseline** | Toggle memory off without losing data for a live before/after comparison — same scoring formula in both modes. |
| **🤖 GitHub Action** | Drop [`.github/workflows/dejadeploy.yml`](.github/workflows/dejadeploy.yml) into any repo; it diffs the PR, calls `POST /analyze`, and posts one updated review comment. |
| **💬 MCP server** | Built-in stdio Model Context Protocol server (`python -m app.mcp_server`) for Claude Desktop, Cursor, and any MCP client — zero extra dependencies. |
| **🎙️ Band AI rooms** | `python -m app.band_bridge` joins a Band room and answers `@mentions` with live risk verdicts. |
| **🛡️ Production-hardened** | Multi-tenant org isolation, OIDC/SSO RBAC, audit log, Redis rate limiting, Prometheus metrics, secret redaction, Alembic migrations, Docker, CI + accuracy gate. |

---

## 🏗️ How it works

```mermaid
flowchart LR
    GH[GitHub PR] -->|Action: git diff| API[FastAPI Backend]
    UI[Next.js SRE Console] <-->|REST + SSE| API
    API <-->|retain / recall / reflect / mental models| HS[(Hindsight Cloud)]
    API -->|JSON + repair + fallback| LLM[Groq / OpenRouter]
    API <-->|analyses & feedback| DB[(SQLite)]
    PM[Postmortem MD] -->|Incident Scribe| HS
    MCP[MCP client<br/>Claude / Cursor] <-->|stdio JSON-RPC| MCPR[app.mcp_server]
    MCPR <-->|REST| API
    BAND[Band AI room] <-->|@mentions| BR[app.band_bridge]
    BR <-->|REST| API
```

See [docs/architecture.md](docs/architecture.md) for the full design.

### How Hindsight memory is used

1. **Multi-bank topology:** Per-service banks (`<org>-svc-<service>`), an org-wide pattern bank (`<org>-org`), and a reviewer feedback bank (`<org>-feedback`).
2. **Retain:** Synthetic & live postmortems, deploy outcomes, config commits, agent experiences, and human feedback verdicts are retained with idempotent `document_id`s.
3. **Recall:** Parallel fan-out queries across config keys, changed files, incident resolvers, deploy-window outcomes, and feedback overrides.
4. **Reflect & Mental Models:** `areflect` synthesizes pre-merge opinions; 3 mental models per service (*What breaks it*, *Go-to people*, *Safe deploy windows*) power `/services/[id]`.
5. **Memory OFF Baseline:** Toggling Memory OFF bypasses Hindsight without deleting data. Scoring uses **one fixed formula in every mode** — 60% LLM score + 40% deterministic score, with no artificial caps or floors — and the response exposes a `score_breakdown` (including per-service details for multi-service PRs) so results are auditable.

See [docs/hindsight-usage.md](docs/hindsight-usage.md) for the complete specification.

---

## 🚀 Quickstart (2 minutes)

**Prerequisites:** [Docker](https://docs.docker.com/get-docker/) (or Python 3.11+ / Node 22+ for local dev), a free [Hindsight Cloud](https://ui.hindsight.vectorize.io) key (promo code `MEMHACK1218`), and a Groq or OpenRouter key.

### Option A — Docker Compose

```bash
git clone https://github.com/sreekardacharla-debug/dejadeploy.git
cd dejadeploy
cp .env.example .env        # fill in HINDSIGHT_API_KEY + GROQ_API_KEY (or OPENROUTER_API_KEY)
docker compose up --build   # frontend → http://localhost:3000 · backend → http://localhost:8000
```

### Option B — Local dev

```bash
make data          # generate the synthetic PayKaro dataset (already bundled, idempotent)
make dev-backend   # Terminal 1 → http://localhost:8000
make dev-frontend  # Terminal 2 → http://localhost:3000
```

Open **http://localhost:3000**, pick **PR #412**, click **Analyze**, and toggle **Memory OFF / ON** to see the difference.

### Verify it yourself

```bash
make test           # backend pytest
make lint           # ruff
make eval           # golden accuracy benchmark gate (precision 1.0 / recall 1.0)
make test-frontend  # tsc + vitest + next build
```

---

## 🧩 Use from Claude Desktop / Cursor / any MCP client

DéjàDeploy ships a **dependency-free MCP stdio server** in `backend/app/mcp_server.py`. Start the backend first, then add this to `claude_desktop_config.json` (Claude Desktop) or `mcp.json` (Cursor):

```json
{
  "mcpServers": {
    "dejadeploy": {
      "command": "python",
      "args": ["-m", "app.mcp_server"],
      "cwd": "/absolute/path/to/dejadeploy/backend",
      "env": {
        "DEJADEPLOY_BACKEND_URL": "http://127.0.0.1:8000",
        "DEJADEPLOY_ADMIN_TOKEN": "<admin token from .env>",
        "DEJADEPLOY_WEBHOOK_TOKEN": "<webhook token from .env>"
      }
    }
  }
}
```

Then ask your assistant: *"Use dejadeploy to analyze PR #412"* or *"Show me the mental models for payments-service"*.

| MCP tool | What it calls | Why it's useful |
|---|---|---|
| `list_services` | `GET /services` | Discover tracked services and their org profile |
| `list_pull_requests` | `GET /prs` | List bundled / demo PRs available for review |
| `list_incidents` | `GET /incidents` | Browse remembered production incidents |
| `analyze_pr` | `POST /prs/{n}/analyze` | Full incident-aware risk verdict for a PR number |
| `analyze_diff` | `POST /analyze` | Review your local `git diff` before pushing |
| `get_service_mental_models` | `GET /memory/mental-models/{service}` | What breaks it, go-to people, safe deploy windows |

Try it from the terminal without any MCP client:

```bash
cd backend
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05"}}' | python -m app.mcp_server
```

---

## 🔌 Adopt in your own repo (5 minutes)

1. **Run DéjàDeploy** — locally (`docker compose up --build`) or deploy [`backend/`](backend/) to Render/Railway/Fly.io (Dockerfile is non-root with a healthcheck). Expose port `8000` publicly or via a tunnel.
2. **Set your org + tokens** in `.env`:
   ```env
   HINDSIGHT_API_URL=https://api.hindsight.ai
   HINDSIGHT_API_KEY=<your-hindsight-key>
   GROQ_API_KEY=<your-groq-key>            # or OPENROUTER_API_KEY
   DEJADEPLOY_ORG=yourcompany              # isolates banks: yourcompany-svc-*, yourcompany-org, yourcompany-feedback
   DEJADEPLOY_WEBHOOK_TOKEN=<strong-random-token>
   DEJADEPLOY_ADMIN_TOKEN=<another-strong-random-token>
   DEJADEPLOY_DEMO_ENABLED=false           # disable demo replay/reset in production
   ```
3. **Register your services** — copy [`backend/config/orgs/example.yaml`](backend/config/orgs/example.yaml) to `backend/config/orgs/<your-org>.yaml` and set `DEJADEPLOY_ORG=<your-org>`. No code changes.
4. **Seed your past outages** — open `/incidents` (or `POST /incidents`) and paste your Markdown postmortems. Incident Scribe retains them into Hindsight immediately.
5. **Connect GitHub** — copy [`.github/workflows/dejadeploy.yml`](.github/workflows/dejadeploy.yml) into your repo and add two Actions secrets:
   - `DEJADEPLOY_PUBLIC_URL` — your hosted backend URL
   - `DEJADEPLOY_WEBHOOK_TOKEN` — matching value from `.env`
6. **Open a pull request** — the workflow diffs the PR, calls `POST /analyze`, and posts/updates one review comment with the risk badge, warnings, fixes, similar incidents, `@suggested_reviewers`, and deploy-window advice.
7. **Close the learning loop** — click **Not relevant** on false positives (`POST /analyses/{id}/feedback`), paste new postmortems into `/incidents`, and review mental models at `/services/<service>`.

### Check local changes before `git push`

```bash
curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -H "X-DejaDeploy-Token: <your-webhook-token>" \
  -d "$(jq -n --arg diff "$(git diff)" '{pr_number: 1, title: "Local pre-push check", author: "dev", unified_diff: $diff, memory_enabled: true}')"
```

### Ask DéjàDeploy from a Band room (optional)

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

## 🛡️ Production hardening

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
- **CI & tests:** [`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs Ruff + pytest + the accuracy benchmark gate on the backend and `tsc --noEmit` + Vitest unit tests + `next build` on the frontend for every push/PR.
- **Accuracy benchmark:** `make eval` (or `python -m app.scripts.eval_accuracy --min-precision 1 --min-recall 1`) runs the offline golden benchmark ([`backend/config/eval/paykaro_golden.json`](backend/config/eval/paykaro_golden.json)) covering incident retrieval precision/recall, active-warning precision/recall, risky-window score separation, and feedback-safeguard suppression. It evaluates the deterministic/retrieval pipeline; live LLM quality is covered separately.
- **Database resilience:** SQLite runs in WAL mode with a busy timeout; non-SQLite engines use connection pre-ping.
- **Live verification:** `DEJADEPLOY_LIVE_TEST=1 pytest -q tests/test_live_integration.py` with real keys checks Hindsight reachability and live LLM JSON output (skipped by default).

---

## 🎬 Demo & Video Guide

- Click-by-click 7-scene walkthrough: [docs/demo-script.md](docs/demo-script.md)
- Complete demo & recording guide (with plain-English glossary & deep examples): [VIDEO_STEPS.md](VIDEO_STEPS.md)

---

## 🧱 Tech Stack & Roadmap

- **Stack:** Python 3.12, FastAPI, SQLModel/SQLite (Postgres optional), `hindsight-client`, Groq / OpenRouter, Next.js 14 (App Router, standalone output), Tailwind CSS, Recharts, Framer Motion, GitHub Actions.
- **Interfaces:** GitHub Actions PR review workflow, MCP stdio server (`backend/app/mcp_server.py`), Band AI room bridge (`backend/app/band_bridge.py`, optional `band` extra), REST API, Prometheus `/metrics`.
- **Roadmap:** PagerDuty/Slack live incident ingestion, Jira postmortem sync, Datadog/Grafana SLO correlation, multi-repo dependency graphs, hosted one-click deploy template.

---

## 🤝 Contributing

Issues and PRs are welcome! Start with [CONTRIBUTING.md](CONTRIBUTING.md), read [SECURITY.md](SECURITY.md) for reporting vulnerabilities, and check the [good-first-issue ideas](CONTRIBUTING.md#good-first-issues).

If DéjàDeploy saves you from one outage (or one bad Friday deploy), **⭐ star the repo** and share it with your on-call team.

---

## 📄 License

[MIT](LICENSE) © 2026 DéjàDeploy contributors
