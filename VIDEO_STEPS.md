# DéjàDeploy — Complete Demo & Video Walkthrough Guide

---

## 1. Plain-English Dictionary (Every Term You Will See on Screen)

If anyone watching is unfamiliar with software operations or SRE terminology, here is what each term on screen means in one line:

| Term on Screen | Simple Meaning |
|---|---|
| **PayKaro** | A realistic demo Indian UPI payments startup (like PhonePe / Paytm) with 5 backend services. |
| **Microservice** (`payments-service`, `kyc-service`, etc.) | One independent part of the app: Payments, Ledger (accounting), Notifications (OTP SMS), Auth (login), and KYC (ID verification). |
| **Pull Request (`PR #412`, `PR #415`)** | A developer proposing a code or configuration change to merge into the live app. |
| **Unified Diff** (Red/Green lines) | Shows what changed in the PR: **Red (`-`)** is the old line, **Green (`+`)** is the new line. |
| **`DB_POOL_MAX`** | Maximum number of database connections `payments-service` can open at once. |
| **PgBouncer (`max_client_conn`)** | The connection pooler sitting in front of Postgres. If you raise `DB_POOL_MAX` in the app without raising `PgBouncer` `max_client_conn`, Postgres runs out of slots and payments crash. |
| **Incident (`INC-2041`, `INC-1987`)** | A numbered production outage report (for example, `INC-2041` was a 47-minute Diwali sale outage). |
| **Postmortem** | The report written after an outage explaining the root cause, impact, error logs, fix, and who resolved it (`@ravi.k`). |
| **Deploy / Rollback** | **Deploy** = pushing a change live. **Rollback** = emergency undo when a deploy breaks production. |
| **SRE (Site Reliability Engineer)** | The engineer responsible for keeping production systems online (e.g. `@ravi.k`). |
| **Hindsight (`world` / `observation` / `experience` / `mental_model`)** | Persistent agent memory: **world** = facts from past outages/deploys; **observation** = patterns consolidated over time; **experience** = past AI reviews and human feedback; **mental_model** = synthesized summary sheets per service. |
| **Feedback (`Not relevant`)** | Telling the reviewer that a warning is a false positive because a safeguard is already present, so future reviews suppress it. |

---

## 2. Deep Explanation With Real Examples (What DéjàDeploy Does & Why It Matters)

### Why Does This Project Exist?
In real engineering teams, developers change code and config settings every day. Sometimes a 1-line setting change crashes production (an **outage**). The team fixes it and writes a **postmortem**.

**The real-world problem:** 2–6 months later, another developer opens a **Pull Request (PR)** with a very similar 1-line change:
- They didn't see the old postmortem (or the engineer who fixed it switched teams or left).
- Automated tests only verify that code compiles — not whether a config change caused an outage 3 months ago.
- Stateless AI code reviewers only read the few lines in front of them and say: *"Looks fine, consider adding tests."*
- **Result:** The exact same outage ships to production a second time.

**What DéjàDeploy does:** Before code merges, DéjàDeploy reads the PR diff, queries **Hindsight** (its persistent memory of past outages, deploy timings, and engineer feedback), and warns the team **with receipts**.

### Deep Example #1 — Stopping a Repeat Outage (`PR #412`)
In **PayKaro**, `payments-service` talks to Postgres through `PgBouncer`:
- **Aug 15 (`INC-1987`):** Ahead of the Independence Day sale, `sneha.p` raised `DB_POOL_MAX` (`50 → 100`) without raising `PgBouncer` `max_client_conn`. UPI payments failed for **31 minutes** (`38,400` failed requests). SRE **`@ravi.k`** fixed it.
- **Oct 20 (`INC-2041`):** Ahead of the Diwali sale, `arjun.n` made the exact same mistake (`DB_POOL_MAX` `80 → 150` without touching `PgBouncer`). UPI crashed for **47 minutes** (`~1.2 lakh` failed transactions, `Rs 18.4 Cr` delayed). **`@ravi.k`** fixed it again.
- **Friday Evening Pattern:** Across 6 months of deploys, **3 of the last 4 Friday evening deploys** (`>= 17:00 IST`) on `payments-service` broke production and had to be **rolled back**.

Now **`PR #412`** opens on **Friday at 6:30 PM IST**, changing `DB_POOL_MAX: 120 → 200` (with PgBouncer untouched):

| Aspect | **Memory OFF** (Stateless AI / Linter) | **Memory ON** (DéjàDeploy + Hindsight) |
|---|---|---|
| **What it sees** | Only the 2 lines changing `120` to `200`. | The diff **plus** 6 months of outages, deploys, and resolvers. |
| **Risk Verdict** | **`LOW`** (Score ~17/100) | **`CRITICAL`** (Score ~87/100) |
| **Advice given** | *"Looks reasonable, consider adding tests."* | **Matches `INC-2041` & `INC-1987`!** Raising `DB_POOL_MAX` without raising PgBouncer `max_client_conn` caused 2 major outages. |
| **Suggested Reviewer** | None | **`@ravi.k`** (resolved both past outages) |
| **Deploy Window Advice** | None | **Avoid Friday evening deploy** — schedule Monday 11:00 IST. |

### Deep Example #2 — Smart Memory, Not Paranoid (`PR #414` & `PR #415`)
1. **Harmless PRs stay `LOW` (`PR #414`):** `PR #414` only edits `README.md` and a startup log line in `ledger-service`. Even with all 25 past outages in memory, DéjàDeploy filters recalled memories against the files and config keys actually modified in the diff — since none match past outages, `PR #414` stays **`LOW`**.
2. **Learning from human feedback (`PR #415`):**
   - Past outage **`INC-1994`**: Raising `MAX_UPLOAD_MB` (`10 → 50`) in `kyc-service` saturated FastAPI workers and caused S3 `503 SlowDown` errors.
   - **`PR #415`** raises `MAX_UPLOAD_MB` (`10 → 20`), **and** enables `USE_PRESIGNED_S3_MULTIPART: true` (direct upload to S3, bypassing workers).
   - First analysis warns about `INC-1994`. An engineer clicks **Not relevant** and enters *"Presigned S3 multipart upload is enabled."* DéjàDeploy retains that into Hindsight's `paykaro-feedback` bank.
   - Re-analyzing `PR #415` suppresses the warning and drops risk to **`LOW`** — while still catching any future PR that raises `MAX_UPLOAD_MB` *without* presigned uploads.

### How All 5 Pages Fit Together
1. **Dashboard (`/`):** Global Memory ON/OFF toggle, live counters across 7 Hindsight banks, **"Replay 6 months of history"** (`Jun → Nov`), and open PRs.
2. **PR Review (`/pr/[n]`):** Side-by-side **Memory OFF vs ON** comparison, **"Why?"** evidence drawer (`INC-2041 → DB_POOL_MAX → PR #412`), and 👍/👎 feedback buttons.
3. **Incidents (`/incidents`):** Paste any new Markdown postmortem → **Incident Scribe** extracts structured facts and retains them into Hindsight immediately.
4. **Services (`/services/[id]`):** Hindsight **Mental Models** (*What breaks it*, *Go-to people*, *Safe deploy windows*) + monthly outage chart.
5. **Memory Explorer (`/memory`):** Searchable inspector for `world`, `experience`, and `observation` memories across all 7 banks.

> **One-Sentence Takeaway:** *"Without Hindsight, an AI code reviewer has amnesia — it judges every PR like it's Day 1. With DéjàDeploy, your team's production outages, deploy history, and engineer feedback become active institutional memory that stops repeat outages before they merge."*

---

## 3. Technical Architecture & Judging Criteria Alignment

- **Hindsight Memory Topology (7 Banks):**
  - 5 per-service banks (`paykaro-svc-payments-service`, `ledger-service`, `notification-service`, `auth-service`, `kyc-service`)
  - 1 org-wide bank (`paykaro-org`) for deploy-window rollback patterns and incident resolvers
  - 1 feedback bank (`paykaro-feedback`) for human overrides
- **Safety & Reliability:**
  - **Hallucination Guard** (`backend/app/services/risk_scoring.py`): Strips any `INC-xxxx` ID not genuinely present in recalled Hindsight memories.
  - **Resilient LLM Client** (`backend/app/llm/groq_client.py`): Retry with exponential backoff, JSON schema repair prompt, fallback model, and deterministic degraded fallback.
  - **Idempotent Replay:** Deterministic `document_id`s (`INC-2041`, `DEP-1002`) prevent duplicate memories on re-runs.

| Judging Criteria | Weight | What This Demo Proves |
|---|---|---|
| **Innovation** | **30%** | Not a chat wrapper — an autonomous pre-merge SRE reviewer combining code review, incident response, and deploy-risk intelligence. |
| **Use of Hindsight Memory** | **25%** | Live before/after contrast (`Memory OFF` vs `ON`), `Jun→Nov` replay learning curve, `"Why?"` evidence drawer, Mental Models, and feedback suppression on `PR #415`. |
| **Technical Implementation** | **20%** | 7 Hindsight banks, parallel recall fan-out, blended LLM + deterministic scoring, Hallucination Guard, SSE streaming, and `.github/workflows/dejadeploy.yml`. |
| **User Experience** | **15%** | Dark SRE console, side-by-side compare mode, animated replay timeline, and clickable evidence panel. |
| **Real-world Impact** | **10%** | Prevents costly repeat outages and preserves tribal knowledge even when senior engineers leave; drops straight into any repo via GitHub Actions. |

---

## 4. Pre-Recording Setup (Before Hitting Record)

### Step A — Start Both Servers
Open two PowerShell terminals in `C:\Users\azureuser\.gemini\antigravity\scratch\dejadeploy`:

**Terminal 1 (Backend on Port 8000):**
```powershell
cd backend
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 (Frontend on Port 3000):**
```powershell
cd frontend
npm run dev
```
Verify `http://127.0.0.1:8000/health` shows `"status":"ok"` and `"hindsight_reachable":true`.

### Step B — Prepare the Browser State
1. Open **http://localhost:3000** in Chrome/Edge at **1920×1080** (or **1280×720**).
2. Click **Reset Memory** in the top-right navbar and wait for `"Memory banks reset to empty state."`
   - *Why:* Starting from `0` memories lets viewers watch the agent learn from scratch.
3. Click the **Memory ON/OFF** pill so it shows **Memory OFF**.
4. Start your screen recording.

---

## 5. Step-by-Step Video Walkthrough (What to Do, What Happens, Why & What to Say)

---

### Step 1 — Introduce the Problem & Dashboard (0:00 – 0:25)
- **Where you are:** `http://localhost:3000` (Dashboard showing `0` Memories Stored and `Memory OFF`).
- **What to do:** Hover over the headline *"DéjàDeploy — your team never ships the same outage twice"*, the 4 stats cards (`0` Memories Stored), and the **PR #412** card.
- **What is happening / Why you do this:** Establishes the Day-1 blank-slate state and frames the business problem immediately (repeat outages happen because teams and tools forget past postmortems).
- **What to say:**
  > "Every production outage teaches an engineering team a painful lesson — and months later, a developer opens a pull request and ships the exact same mistake again.  
  > This is **DéjàDeploy**, a PR-time AI reliability reviewer powered by **Hindsight** memory. Here we have **PayKaro**, an Indian UPI startup with 5 microservices. Right now DéjàDeploy has zero memories — let's see what happens when it reviews a risky pull request without memory."

---

### Step 2 — Run the "Before" Baseline With Memory OFF on `PR #412` (0:25 – 0:55)
- **Where you are:** Click **Open PR Review** on **PR #412** (`http://localhost:3000/pr/412`).
- **What to do:**
  1. Point at the diff on the left (`- DB_POOL_MAX: 120` → `+ DB_POOL_MAX: 200`, noting PgBouncer is untouched).
  2. Confirm the navbar toggle reads **Memory OFF**.
  3. Click **Analyze (Memory OFF)**.
  4. Point at the **LOW** risk badge and generic summary.
- **What is happening:** Because `memory_enabled=false`, the backend skips Hindsight `arecall` / `areflect` and evaluates only the raw diff.
- **Why you do this:** Proves the **Before** baseline required by the judging criteria — without Hindsight, even a dangerous config change opened on a Friday evening looks harmless (`LOW` risk).
- **What to say:**
  > "Here is **PR #412**, raising `DB_POOL_MAX` from 120 to 200 in `payments-service` on a Friday evening at 6:30 PM IST.  
  > With **Memory OFF**, the reviewer only sees those two lines in isolation. It gives a **LOW RISK** score and generic advice: *'consider adding tests.'* A stateless reviewer would let this merge and take down UPI payments."

---

### Step 3 — Replay 6 Months of History Into Hindsight (0:55 – 1:30)
- **Where you are:** Click **Dashboard** in the top navbar (`http://localhost:3000`).
- **What to do:**
  1. Toggle the top-right pill to **Memory ON**.
  2. Click **Replay 6 months of history**.
  3. Wait while `Jun 2026 → Nov 2026` animates, counters climb, and incidents (`INC-1987`, `INC-2041`, `INC-2077`) appear in the live log.
- **What is happening:** `GET /demo/replay` streams 6 months of PayKaro history (config commits, 180 deploys, 25 incidents + postmortems) via Server-Sent Events into 7 Hindsight Cloud banks using `aretain_batch`, then refreshes all service Mental Models.
- **Why you do this:** Demonstrates real **learning over time** — viewers watch institutional memory accumulate across months and turn into `world` facts and consolidated `observations`.
- **What to say:**
  > "Now I'll turn **Memory ON** and click **Replay 6 months of history**.  
  > Over Server-Sent Events, DéjàDeploy ingests 6 months of commits, 180 deploys, and 25 postmortems into **7 Hindsight Cloud banks** — one per service, an org-wide bank for deploy timing and resolvers, and a feedback bank. Watch the counters climb as Hindsight extracts world facts, builds observations, and refreshes each service's mental models."

---

### Step 4 — Compare `Memory OFF` vs `ON` & Inspect the "Why?" Panel on `PR #412` (1:30 – 2:10)
- **Where you are:** Click **Open PR Review** on **PR #412** (`http://localhost:3000/pr/412`).
- **What to do:**
  1. Click **Compare OFF vs ON** in the PR header.
  2. Point at the side-by-side cards: **Memory OFF (`LOW`)** vs **Memory ON (`CRITICAL`)**.
  3. Point at **`INC-2041`** and **`INC-1987`**, **`@ravi.k`**, the PgBouncer fix, and the Friday deploy warning.
  4. Click **Why?** on the Memory ON card.
  5. Inside the drawer, point at the **Causal Evidence Chain** (`INC-2041 → DB_POOL_MAX → PR #412`), **Hindsight Reflect Synthesis**, and recalled memories with `world` / `observation` / `experience` badges, then close the drawer.
- **What is happening:** Parallel `arecall` queries hit `paykaro-svc-payments-service` (for `DB_POOL_MAX` and `config/payments.yaml`) and `paykaro-org` (for Friday evening deploy rollback rates and past resolvers), `areflect` synthesizes the risk opinion, and the Hallucination Guard verifies every cited `INC-xxxx` ID exists in recalled memory.
- **Why you do this:** Delivers the clearest before/after proof and proves **zero hallucination** — judges can see the exact Hindsight memories backing every claim.
- **What to say:**
  > "Now let's run **Compare OFF vs ON** on **PR #412**. Side-by-side, the difference is night and day: **Memory OFF** says `LOW`, while **Memory ON** flags **`CRITICAL RISK`**.  
  > Hindsight recalls **INC-2041** (our 47-minute Diwali outage) and **INC-1987** (Independence Day) — both caused by bumping `DB_POOL_MAX` without raising PgBouncer `max_client_conn`. It recommends the exact PgBouncer fix, suggests **`@ravi.k`** who fixed both outages, and warns **against Friday evening deploys** because 3 of the last 4 Friday payments deploys rolled back.  
  > Clicking **Why?** shows the causal chain and every recalled `world`, `observation`, and `experience` memory — and a deterministic hallucination guard strips any incident ID not actually returned by Hindsight."

---

### Step 5 — Prove the Human Feedback Loop on `PR #415` (2:10 – 2:40)
- **Where you are:** Return to **Dashboard** → Click **Open PR Review** on **PR #415** (`http://localhost:3000/pr/415`).
- **What to do:**
  1. Ensure navbar says **Memory ON** and click **Analyze (Memory ON)** → it raises a warning citing `INC-1994`.
  2. Click **Not relevant** on that warning.
  3. Type: `Presigned S3 multipart upload is already enabled in this PR` and click **Submit**.
  4. Click **Analyze (Memory ON)** again → point at **SUPPRESSED BY FEEDBACK** and the **`LOW`** risk badge.
- **What is happening:** `POST /analyses/{id}/feedback` saves the verdict to SQLite and calls `aretain_feedback(..., context="reviewer_feedback")` into `paykaro-feedback` and `paykaro-svc-kyc-service`. On re-analysis, DéjàDeploy recalls the feedback, verifies the safeguard (`presigned`) exists in the diff, and suppresses the false positive.
- **Why you do this:** Proves the agent **adapts to human feedback** across interactions (so it doesn't spam noisy warnings) while still protecting against unsafe PRs missing the safeguard.
- **What to say:**
  > "An AI reviewer also has to learn from team feedback. On **PR #415**, DéjàDeploy warns about `INC-1994` (a past KYC upload outage). However, this PR already enables `USE_PRESIGNED_S3_MULTIPART: true`.  
  > When I click **Not relevant** and give the reason, DéjàDeploy retains that into Hindsight's feedback memory. Re-analyzing immediately suppresses the warning and drops risk to **LOW** — while still catching future PRs that raise `MAX_UPLOAD_MB` without presigned uploads."

---

### Step 6 — Show Incident Scribe, Mental Models & Real-World GitHub Action (2:40 – 3:05)
- **Where you are:** **Incidents** (`/incidents`), **Services** (`/services/payments-service`), and optionally **Memory Explorer** (`/memory`).
- **What to do:**
  1. On `/incidents`, click **Load sample postmortem** → click **Extract Facts & Retain to Hindsight** → point at `Retained to Hindsight ✓`.
  2. Click **Services** (`/services/payments-service`) → point at the 3 **Mental Models** cards and the **Incidents Over Time** chart.
  3. *(Optional)* Open **Memory Explorer** (`/memory`) briefly to show bank/type/keyword filters.
- **What is happening:** `POST /incidents` extracts structured fields from Markdown and retains them via `aretain_incident`; `/services/[id]` queries Hindsight Mental Models (`breaks`, `experts`, `windows`) and aggregates monthly incident counts.
- **Why you do this:** Closes the full lifecycle (new outages feed back into memory automatically) and shows real-world CI/CD adoption via `.github/workflows/dejadeploy.yml`.
- **What to say:**
  > "New outages close the loop automatically: pasting a postmortem on **Incidents** runs **Incident Scribe** to extract structured facts into Hindsight.  
  > On **Services**, Hindsight **Mental Models** synthesize what breaks each service, who the experts are, and safe deploy windows alongside incident trends.  
  > Finally, our GitHub Action connects any live repo to `POST /analyze` so teams get this institutional memory directly on every GitHub PR — stopping repeat outages before they ever merge. Thank you!"

---

## 6. Judge Live Q&A Cheat Sheet

1. **"What if the LLM hallucinates a fake incident ID like `INC-9999`?"**
   - `apply_hallucination_guard()` in `backend/app/services/risk_scoring.py` intersects every cited ID against incident IDs actually present in the recalled Hindsight memories and strips anything ungrounded.
2. **"What if a PR is harmless (like a README or log tweak)?"**
   - Test **PR #414** live — `extract_change_relevant_memories()` checks whether recalled incidents match the actual changed files/config keys, so PR #414 stays **`LOW`** even with full memory ON.
3. **"What if Hindsight or the LLM API rate-limits or goes down during a deploy?"**
   - `JsonLLMClient` (`backend/app/llm/groq_client.py`) retries with backoff, runs a JSON schema repair prompt on malformed output, switches to a fallback model, and returns a valid `status: "degraded"` report instead of crashing CI.
4. **"How do you prevent duplicate memories if replay runs twice?"**
   - Every retained incident, deploy, commit, and feedback uses a deterministic `document_id` (e.g. `INC-2041`, `DEP-1002`), making retention idempotent.

---

## 7. Submission Checklist (Hackathon PDF)

- [x] **GitHub Security:** Real API keys live locally in gitignored `.env`; `.env.example` contains placeholders only.
- [x] **GitHub Repository:** Clean codebase, `README.md`, `docs/architecture.md`, `docs/hindsight-usage.md`, `docs/demo-script.md`, `.github/workflows/dejadeploy.yml`, and passing tests (`cd backend; .venv\Scripts\python.exe -m pytest -v` → 11/11 passed).
- [ ] **Demo Video:** Record Sections 4 & 5 above (under 3 minutes).
- [ ] **Band AI Desktop:** Install/use Band AI Desktop per PDF Page 2 (`https://www.band.ai`).
- [ ] **Content Deliverables:** Complete the Article, Social Media post, and Video per the Hackathon Content Guide.
