# Security Policy

## Supported versions

DéjàDeploy is actively maintained on the `main` branch. Security fixes land on `main` and are documented in release notes.

## Reporting a vulnerability

Please **do not** open a public issue for security problems.

1. Use GitHub's private vulnerability reporting: open the repository's **Security → Report a vulnerability** page (or the [security advisories](https://github.com/sreekardacharla-debug/dejadeploy/security/advisories) tab).
2. Include a description of the issue, reproduction steps, affected endpoints/configuration, and impact.
3. You can expect an initial acknowledgement within a few days. We'll coordinate a fix and disclosure timeline with you.

## Security model & hardening

DéjàDeploy is designed to run safely on shared infrastructure:

- **`POST /analyze` fails closed:** `DEJADEPLOY_WEBHOOK_TOKEN` must be set to a real value (not `replace_me`), otherwise the endpoint returns `503`.
- **Console/API auth:** `DEJADEPLOY_ADMIN_TOKEN`, per-org `DEJADEPLOY_ORG_TOKENS`, or OIDC bearer JWTs with an admin role protect all non-public routes.
- **Multi-tenant isolation:** org tokens scope profiles, datasets, Hindsight banks, and audit records; tokens cannot switch orgs via headers.
- **Rate limits & body caps:** sliding-window rate limiter (in-process or Redis) and `MAX_REQUEST_BYTES`.
- **Audit log:** state-changing requests and `401`/`403` responses are recorded in `audit_log`.
- **Secret hygiene:** mounted `*_FILE` secrets are supported; logs are scrubbed by a redaction filter; `.env` and `*.db*` files are git-ignored.

## Handling secrets

- Never commit `.env`, API keys, webhook tokens, or database files.
- Prefer `DEJADEPLOY_ADMIN_TOKEN_FILE`, `DEJADEPLOY_WEBHOOK_TOKEN_FILE`, `HINDSIGHT_API_KEY_FILE`, `GROQ_API_KEY_FILE`, `OPENROUTER_API_KEY_FILE` in production.
- Rotate any credential that was ever pasted into an issue, log, or commit.
- For shared deployments set `DEJADEPLOY_DEMO_ENABLED=false` to disable `/demo/replay` and `/demo/reset`.
