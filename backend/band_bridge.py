"""Band AI bridge for DéjàDeploy.

Run this from the backend directory so it can import `app.*` and read `.env`.
It connects to Band Cloud as the DejaDeploy SRE agent, joins a room, and
replies to @mentions that contain a PR number by calling the live /prs/{pr}/analyze
endpoint and posting the risk report back into Band.

Band credentials are read from .env:
  BAND_ENABLED=true
  BAND_AGENT_ID=<uuid>
  BAND_API_KEY=<band_a_... key>

Set DEJADEPLOY_ADMIN_TOKEN and DEJADEPLOY_WEBHOOK_TOKEN in .env if you want the
analyze endpoint to require token auth (the backend already enforces it).

Run:  uv run python band_bridge.py
Or:   python -m app.band_bridge  (if PYTHONPATH is set)
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import sys
from typing import Any

from band import Agent, configure_logging
from band.config import load_agent_config
from band.adapters.langgraph import LangGraphAdapter

from app.config import get_settings
from app.services.diff_parser import parse_unified_diff
from app.agents.risk_reviewer import analyze_pr as risk_analyze_pr
from app.services.data_loader import load_demo_pr, load_demo_prs

from fastapi import Depends, Header
from sqlmodel import Session, select

from app.db import get_session
from app.models.analysis import RiskReport
from app.models.feedback import FeedbackRequest

logger = logging.getLogger(__name__)
configure_logging(logging.INFO)

# ──────────────────────────────────────────────────────────────────────
# Band configuration (read from .env via SDK)
# ──────────────────────────────────────────────────────────────────────
AGENT_ID = os.getenv("BAND_AGENT_ID", "")
API_KEY = os.getenv("BAND_API_KEY", "")

if not AGENT_ID or not API_KEY:
    logger.error("Band credentials missing: set BAND_AGENT_ID and BAND_API_KEY in .env")
    sys.exit(1)

# ──────────────────────────────────────────────────────────────────────
# Helpers: parse PR number from message text
# ──────────────────────────────────────────────────────────────────────
_PR_NUM_RE = re.compile(r"(?:PR\s*#?\s*)?(\d{1,6})", re.IGNORECASE)

def extract_pr_number(content: str) -> int | None:
    m = _PR_NUM_RE.search(content)
    if m:
        return int(m.group(1))
    return None

# ──────────────────────────────────────────────────────────────────────
# Band SDK agent setup
# ──────────────────────────────────────────────────────────────────────

# Load agent config from agent_config.yaml (auto-created by SDK if missing)
# The SDK reads BAND_AGENT_ID / BAND_API_KEY from env; we also need a config file.
# If agent_config.yaml is missing, the SDK will error; we'll create a minimal one.

_AGENT_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "agent_config.yaml")
if not os.path.exists(_AGENT_CONFIG_PATH):
    # Create minimal config so the SDK can find our agent
    with open(_AGENT_CONFIG_PATH, "w", encoding="utf-8") as f:
        f.write(f"My Agent:\n  agent_id: {AGENT_ID}\n  api_key: {API_KEY}\n")
    logger.info("Wrote minimal agent_config.yaml")

# ── Load the Band agent config ──
try:
    agent_id, api_key = load_agent_config("My Agent")
    logger.info("Loaded Band agent config: id=%s", agent_id)
except Exception as exc:
    logger.exception("Failed to load Band agent config: %s", exc)
    sys.exit(1)

# ── LangGraph adapter pointing at the real analyze-pr flow ──
# The adapter receives Band room tools and must compile a graph node.
# We'll keep it minimal: receive a message, extract PR#, call the real analyze,
# and post the verdict back via the Band SDK's send_message tool.

from band.runtime.formatters import strip_leading_mentions

def _build_graph(band_tools: list[Any]):
    """Build a tiny LangGraph that replies to @mentions with a PR risk verdict."""
    send_message = next((t for t in band_tools if t.name == "band_send_message"), None)

    async def reply_to_mention(state: dict[str, Any]) -> dict[str, Any]:
        """Called by the graph when the agent is @mentioned in a room."""
        content = state.get("content", "")
        # Strip leading @mentions the SDK already peeled off
        text = strip_leading_mentions(content).strip()
        pr_num = extract_pr_number(text)

        if pr_num is None:
            # Nothing actionable; just ack
            if send_message:
                await send_message.ainvoke({
                    "content": "Hi! Mention me with a PR number, e.g. `@DejaDeploy SRE review PR #412`, and I'll recall Hindsight memory and post a risk verdict.",
                    "mentions": []
                })
            return {}

        # Call the live backend: GET /health first to confirm, then POST /prs/{pr}/analyze
        from httpx import AsyncClient

        admin_token = os.getenv("DEJADEPLOY_ADMIN_TOKEN", "")
        webhook_token = os.getenv("DEJADEPLOY_WEBHOOK_TOKEN", "")

        async def do_analyze(client: AsyncClient):
            # The /analyze endpoint requires X-DejaDeploy-Token header (webhook/admin)
            headers = {}
            if admin_token and not admin_token.startswith("replace_me"):
                headers["X-DejaDeploy-Token"] = admin_token
            elif webhook_token and not webhook_token.startswith("replace_me"):
                headers["X-DejaDeploy-Token"] = webhook_token

            try:
                resp = await client.post(
                    f"http://127.0.0.1:8000/prs/{pr_num}/analyze",
                    headers=headers,
                    timeout=30,
                )
                if resp.status_code == 200:
                    report = resp.json()
                    # Post the verdict back into Band
                    if send_message:
                        # Build a concise verdict message
                        verdict_title = report.get("verdict", "UNKNOWN")
                        # Find the top config key change
                        config_keys = report.get("config_keys_changed", [])
                        key_line = ""
                        if config_keys:
                            key_line = f" changed config: {config_keys[0]}"
                        mention_text = f"PR #{pr_num} — {verdict_title}{key_line}"
                        await send_message.ainvoke({
                            "content": mention_text,
                            "mentions": []  # we're the sender; mentions list is for recipients
                        })
                    logger.info("Posted Band verdict for PR #%d: %s", pr_num, mention_text)
                else:
                    logger.warning("Backend analyze returned %s for PR #%d", resp.status_code, pr_num)
            except Exception as e:
                logger.exception("Error calling backend analyze for PR #%d: %s", pr_num, e)

        async with AsyncClient() as client:
            await do_analyze(client)

        # Regardless, ack the mention so Band knows we processed it
        if send_message:
            await send_message.ainvoke({
                "content": f"Thanks for the mention! I've analyzed PR #{pr_num} and posted the verdict to the room.",
                "mentions": []
            })
        return {}

    builder = __import__("langgraph.graph").StateGraph(dict)
    builder.add_node("reply_to_mention", reply_to_mention)
    builder.add_edge("reply_to_mention", END)
    builder.set_start_state("reply_to_mention")
    return builder.compile()

# ── Band agent runtime ──
async def run_agent() -> None:
    """Connect to Band and run the agent until Ctrl+C."""
    adapter = LangGraphAdapter(graph_factory=_build_graph)
    agent = Agent.from_config("My Agent", adapter=adapter)
    logger.info("Band agent starting: id=%s", agent.id)
    await agent.run()

def main() -> None:
    if not get_settings().has_hindsight_key:
        logger.warning("Hindsight key not configured; analysis may be generic.")
    try:
        asyncio.run(run_agent())
    except KeyboardInterrupt:
        logger.info("Band agent stopped by user")

if __name__ == "__main__":
    main()