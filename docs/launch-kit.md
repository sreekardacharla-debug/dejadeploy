# DéjàDeploy Launch Kit — how to turn a good repo into a starred repo

This is a practical playbook for getting GitHub stars the legitimate way: make the project **instantly understandable, instantly try-able, and easy to share**, then put it in front of the right communities.

> ⚠️ Never buy or bot stars. Fake stars get repos flagged, lose trust, and hurt ranking more than they help.

---

## 1. The 5 things every starred developer-tool repo has

| Lever | What "good" looks like | Status in DéjàDeploy |
|---|---|---|
| **30-second comprehension** | Banner, one-line pitch, "Why", screenshot above the fold | ✅ Banner + screenshots + Memory ON/OFF table in README |
| **Instant try** | One command to run, or a public demo link | ✅ `docker compose up --build` + ✅ public demo link (temporary Cloudflare tunnel — see §3) |
| **Credible engineering** | CI badge, tests, eval gate, license, security notes | ✅ CI + 85 tests + eval gate + MIT + SECURITY.md |
| **Shareable hook** | One thing people can repeat in a sentence | ✅ "PR-time AI reviewer powered by your incident memory" + MCP + Band AI + GitHub Action |
| **Distribution** | Launch posts, awesome lists, communities | ⬜ use the templates below |

---

## 2. Repo settings checklist (5 minutes)

Do these on **https://github.com/sreekardacharla-debug/dejadeploy**:

- [x] **About → Description:** `PR-time AI reliability reviewer powered by Hindsight memory — remembers past outages and warns before the same mistake ships again. FastAPI + Next.js + MCP + GitHub Action.`
- [x] **Topics:** `ai`, `sre`, `devops`, `code-review`, `pull-request-review`, `incident-management`, `hindsight`, `memory`, `llm`, `agents`, `mcp`, `model-context-protocol`, `fastapi`, `nextjs`, `github-actions`, `band-ai`
- [ ] **Social preview image:** upload `docs/assets/social-preview.png` (1280×640, rendered from `docs/assets/social-preview.svg`) in Settings → General → Social preview.
- [ ] **Homepage:** set to the live demo URL (Settings → General → Homepage, or `gh repo edit sreekardacharla-debug/dejadeploy --homepage <url>`).
- [ ] **Include in the home page:** check "Used by" / disable if noisy — keep Releases, Packages, and Discussions visible.
- [x] **Enable Discussions** (Settings → Features → Discussions). Issue template links to it.
- [x] **Add a release:** `v7.52.0` published at https://github.com/sreekardacharla-debug/dejadeploy/releases/tag/v7.52.0 — Releases show on the repo sidebar and are picked up by "new release" feeds.
- [ ] **Pin the repo** on your GitHub profile.
- [ ] **Add a demo GIF** to the README top: record 15–20s of toggling Memory OFF → ON on PR #412 (Windows: Xbox Game Bar `Win+G`, or `Cap` app → export GIF, compress with `gifski`/ezgif to < 5 MB).

---

## 3. The single biggest missing piece: a public demo

> **Status:** a working temporary demo is live at
> **https://paintball-arrivals-carries-pharmaceutical.trycloudflare.com** (frontend, Cloudflare quick tunnel →
> local Next.js build) → backend at **https://mega-cold-gzip-troops.trycloudflare.com** (FastAPI on `127.0.0.1:8000`
> with real Hindsight memory, 4 demo PRs, 25 incidents, 4,820 memories). Quick tunnels are ephemeral: they die when
> the host machine or `cloudflared` processes stop, so treat the README link as launch-week temporary and replace it
> with a permanent host when one is available.

A dead or missing demo link is the #1 reason people bounce before starring. The options considered:

1. **Render Blueprint (free tier):** backend Docker service + frontend Docker service, set env vars from `.env.example`, set `DEJADEPLOY_DEMO_ENABLED=true` for the public demo, `DEJADEPLOY_ADMIN_TOKEN` empty for demo mode or expose via a read-only token. — *Bundled: `render.yaml` + "Deploy to Render" button in README.*
2. **Railway / Fly.io:** deploy `backend/` Dockerfile; deploy `frontend/` or use Vercel with `NEXT_PUBLIC_API_URL` pointing at the backend.
3. **Temporary:** Cloudflare quick tunnel (`cloudflared tunnel --url http://localhost:8000`) for the launch week, clearly marked as a demo link. *(Currently in use — see status above.)*

Then put the link in the repo **Homepage** field and at the top of the README ("Live demo" button).

---

## 4. Launch copy (edit before posting)

### Show HN

**Title:** `Show HN: DéjàDeploy – PR reviewer that remembers your past outages`

**Body:**
> I kept seeing the same class of production incidents repeat after a year or two: someone bumps a pool size, or removes a timeout, and nobody remembers the postmortem from last Diwali.
>
> DéjàDeploy is an open-source PR-time reviewer that retains your postmortems in Hindsight (long-term agent memory), then recalls the relevant incidents when a pull request touches risky config/code. With memory off it gives generic advice; with memory on it flags "this matches INC-2041, also raise PgBouncer max_client_conn, suggested reviewer @ravi.k, avoid Friday deploy".
>
> It works as a GitHub Action, an MCP server (Claude/Cursor), or a Band AI room agent. FastAPI + Next.js, 85 tests, golden eval gate in CI, Docker one-liner. MIT licensed.
>
> Try it: `docker compose up --build` or the live demo: <link>. Feedback on the scoring honesty and memory design very welcome.

### Reddit (r/devops, r/SideProject, r/selfhosted)

**Title:** `I built an open-source PR reviewer that remembers your past production incidents (Hindsight memory, GitHub Action, MCP)`

**Body:**
> Every postmortem doc dies in Confluence. I wanted that memory to show up at review time.
>
> DéjàDeploy keeps an incident memory per service, reads your Markdown postmortems, and comments on PRs when a diff resembles a past outage. You can see the "Memory OFF vs Memory ON" comparison in the README (PR #412 goes from MEDIUM 36/100 to CRITICAL 95/100; PR #415 drops to LOW after feedback suppression).
>
> Stack: FastAPI + Next.js + Hindsight + Groq/OpenRouter. Includes GitHub Action, MCP server for Claude Desktop/Cursor, Band AI bridge, Prometheus metrics, OIDC, audit log. MIT.
>
> Repo + demo: <link>. Would love feedback on what would make this usable on your team.

### X / Twitter thread

1. `Your team forgot last year's outage again. DéjàDeploy is an open-source PR reviewer that remembers it for you 🧠`
2. `It stores postmortems in Hindsight memory, recalls similar incidents when a PR touches risky code/config, and posts the verdict on the PR.`
3. `Memory OFF: MEDIUM 36/100. Memory ON: CRITICAL 95/100 — matches INC-2041, flags PgBouncer, suggests reviewer.`
4. `Ships as: GitHub Action · MCP server (Claude/Cursor) · Band AI room agent · Docker one-liner. FastAPI + Next.js, 85 tests.`
5. `MIT licensed. Star / try it here → <link>`

### LinkedIn

> After seeing the same class of outages repeat across teams, I built DéjàDeploy: an open-source PR-time reliability reviewer powered by Hindsight memory. It keeps your postmortems alive and reminds reviewers when a change looks like a past incident. Includes a GitHub Action, MCP server, Band AI bridge, honest Memory ON/OFF scoring, and production hardening (OIDC, audit log, rate limits, Prometheus). Link in comments. Feedback welcome!

---

## 5. Where to submit (in order)

1. **Hacker News Show HN** — Tuesday–Thursday, 8–10am ET. Be present in comments for the first 3 hours.
2. **Reddit:** r/devops, r/SideProject, r/selfhosted, r/LocalLLaMA (focus on MCP/agents angle for the last two). Space posts out; don't spam the same text.
3. **Awesome lists** (PRs welcome): `awesome-ai-agents`, `awesome-mcp-servers`, `awesome-sre`, `awesome-devops`, `awesome-code-review`, `awesome-hindsight` / memory-for-agents lists. Add one line + link, follow each list's contribution rules.
4. **MCP directories:** `mcp.so`, `Smithery`, `Glama`, `PulseMCP` — list the stdio server with config snippet.
5. **Band AI community / Discord** — share the bridge in their showcase channel.
6. **Dev.to / Hashnode** — cross-post a "How I built incident-aware PR review with Hindsight memory" article linking the repo.
7. **Product Hunt** — only after the live demo is stable.

---

## 6. Seven-day schedule

| Day | Action |
|---|---|
| 1 | Repo settings, topics, social preview, release tag, live demo link, 15s GIF in README |
| 2 | Post Show HN (morning ET); reply to every comment |
| 3 | Reddit r/devops + r/SideProject |
| 4 | Submit to 3 awesome lists + 3 MCP directories |
| 5 | Publish technical deep-dive ("How Memory ON vs OFF scoring stays honest") on Dev.to, cross-post to X/LinkedIn |
| 6 | Share in Band/Discord communities; ask 5 engineer friends for honest feedback (not stars) |
| 7 | Review issues/PRs, label good-first-issues, thank contributors, plan next release |

---

## 7. After launch: what keeps stars coming

- **Merge PRs quickly** and label `good first issue` — contributors share repos they contributed to.
- **Ship small visible releases** (deploy template, Slack adapter, GIF, MCP directory update) and add them to Releases.
- **Keep the README fresh** — the Memory ON/OFF comparison and screenshots are the strongest assets.
- **Write one short post per integration** ("Use DéjàDeploy from Claude Desktop", "Ask DéjàDeploy in Band rooms") and link them from the README.
- **Measure:** GitHub Traffic (views → clones → stars), referrers, and which README links get clicked. Double down on the channel that converts.

Realistic expectations: most great repos get their first 50–100 stars from a single successful launch post plus months of consistent usefulness. Optimize for the click-through from README to "try it" — stars follow.
