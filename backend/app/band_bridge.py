"""Band AI room bridge for DéjàDeploy.

This module lets DéjàDeploy answer in a **Band** room: when someone @mentions the
agent with a PR number (e.g. ``@DejaDeploy review PR #412``), the bridge calls the
live ``POST /prs/{n}/analyze`` endpoint and posts the risk verdict back into the room.

Design notes
------------
* **No import-time side effects.** Importing this module never requires the
  ``band`` SDK, network access, or credentials. The ``band``/``langgraph``/``httpx``
  imports happen lazily inside :func:`run_agent` / :func:`analyze_pr_via_backend`.
* **Pure, testable core.** :func:`extract_pr_number`, :func:`strip_leading_mentions`,
  :func:`build_auth_headers`, :func:`format_verdict_message` and
  :func:`handle_message` are dependency-free and unit-tested in
  ``tests/test_band_bridge.py``.
* **Optional runtime.** Running the live agent needs the optional extra
  ``band-sdk[langgraph]`` (``pip install -e ".[band]"``) plus Band credentials in
  ``.env``::

      BAND_ENABLED=true
      BAND_AGENT_ID=<agent uuid>
      BAND_API_KEY=<band_a_... key>

  and, if the backend enforces auth::

      DEJADEPLOY_ADMIN_TOKEN=<token>      # preferred for /prs/{n}/analyze

Run it from the ``backend/`` directory::

    python -m app.band_bridge
"""

from __future__ import annotations

import logging
import os
import re
from typing import Any, Awaitable, Callable, Mapping, Protocol

logger = logging.getLogger(__name__)

DEFAULT_BACKEND_URL = "http://127.0.0.1:8000"
ANALYZE_TIMEOUT_SEC = 30.0

HELP_MESSAGE = (
    "Hi! Mention me with a PR number — e.g. `@DejaDeploy SRE review PR #412` — "
    "and I'll recall Hindsight memory and post a risk verdict."
)

# Match "PR #412", "pr 412", "PR412", or "#412" — but *not* a bare number such as
# "deploy at 5pm". Requiring the PR token or a leading '#' avoids false positives.
_PR_NUM_RE = re.compile(r"(?:\bpr\s*#?\s*|#)(\d{1,6})", re.IGNORECASE)
_LEADING_MENTION_RE = re.compile(r"^\s*(?:@[\w.\-]+\s*)+")
_PLACEHOLDER_PREFIX = "replace_me"


class BandBridgeError(RuntimeError):
    """Base error for the Band bridge."""


class BandNotInstalledError(BandBridgeError):
    """Raised when the optional ``band-sdk`` dependency is missing."""


class BandCredentialsMissingError(BandBridgeError):
    """Raised when ``BAND_AGENT_ID`` / ``BAND_API_KEY`` are not configured."""


class BackendAnalyzeError(BandBridgeError):
    """Raised when the DéjàDeploy backend returns a non-200 analyze response."""

    def __init__(self, status_code: int, pr_number: int) -> None:
        super().__init__(f"Backend analyze returned {status_code} for PR #{pr_number}")
        self.status_code = status_code
        self.pr_number = pr_number


class SendMessage(Protocol):
    """Minimal callable shape used to post a message back into a Band room."""

    async def __call__(self, content: str) -> Any: ...


# --------------------------------------------------------------------------- #
# Pure helpers
# --------------------------------------------------------------------------- #
def strip_leading_mentions(text: str) -> str:
    """Remove leading ``@handle`` mentions from a room message."""
    return _LEADING_MENTION_RE.sub("", text or "").strip()


def extract_pr_number(content: str) -> int | None:
    """Return the PR number referenced in ``content``, or ``None``.

    Requires a ``PR`` token or a leading ``#`` so plain numbers are ignored::

        >>> extract_pr_number("review PR #412")
        412
        >>> extract_pr_number("#412 please")
        412
        >>> extract_pr_number("deploy at 5pm")
    """
    match = _PR_NUM_RE.search(content or "")
    if not match:
        return None
    return int(match.group(1))


def _is_usable_token(token: str | None) -> bool:
    return bool(token) and not token.strip().lower().startswith(_PLACEHOLDER_PREFIX)


def build_auth_headers(admin_token: str | None, webhook_token: str | None) -> dict[str, str]:
    """Pick a usable token and return the ``X-DejaDeploy-Token`` header.

    Prefers the admin token, then the webhook token; ignores empty/``replace_me``
    placeholders. Returns an empty dict when no usable token exists (local demo).
    """
    if _is_usable_token(admin_token):
        return {"X-DejaDeploy-Token": admin_token.strip()}  # type: ignore[union-attr]
    if _is_usable_token(webhook_token):
        return {"X-DejaDeploy-Token": webhook_token.strip()}  # type: ignore[union-attr]
    return {}


def format_verdict_message(report: Mapping[str, Any]) -> str:
    """Render a ``RiskReport`` payload as a concise Band room message."""
    level = str(report.get("risk_level", "UNKNOWN"))
    score = report.get("risk_score")
    header = f"PR #{report.get('pr_number', '?')} — {level}"
    if isinstance(score, int):
        header += f" ({score}/100)"

    lines = [header]
    summary = report.get("summary")
    if summary:
        lines.append(str(summary))

    warnings = report.get("warnings") or []
    if warnings:
        lines.append("Warnings:")
        for warning in warnings[:5]:
            severity = str(warning.get("severity", "medium")).upper()
            title = warning.get("title", "")
            lines.append(f"- [{severity}] {title}")

    incidents = report.get("similar_incidents") or []
    if incidents:
        lines.append("Similar incidents: " + ", ".join(str(i) for i in incidents))

    reviewers = report.get("suggested_reviewers") or []
    if reviewers:
        handles = ", ".join("@" + str(r).lstrip("@") for r in reviewers)
        lines.append("Suggested reviewers: " + handles)

    advice = report.get("deploy_window_advice")
    if advice:
        lines.append("Deploy window: " + str(advice))

    room_url = report.get("band_room_url")
    if room_url:
        lines.append("Room: " + str(room_url))

    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Backend call
# --------------------------------------------------------------------------- #
async def analyze_pr_via_backend(
    pr_number: int,
    *,
    backend_url: str = DEFAULT_BACKEND_URL,
    memory_enabled: bool = True,
    headers: Mapping[str, str] | None = None,
    client: Any = None,
) -> dict[str, Any]:
    """POST ``/prs/{n}/analyze`` and return the parsed JSON report.

    ``client`` may be an ``httpx.AsyncClient``-like object (used in tests). When
    omitted, a short-lived ``httpx.AsyncClient`` is created.
    """
    url = f"{backend_url.rstrip('/')}/prs/{pr_number}/analyze"
    payload = {"memory_enabled": memory_enabled}
    request_headers = dict(headers or {})

    async def _post(http: Any) -> dict[str, Any]:
        response = await http.post(url, json=payload, headers=request_headers, timeout=ANALYZE_TIMEOUT_SEC)
        if response.status_code != 200:
            raise BackendAnalyzeError(response.status_code, pr_number)
        return response.json()

    if client is not None:
        return await _post(client)

    import httpx  # lazy: only needed at runtime

    async with httpx.AsyncClient() as http:
        return await _post(http)


# --------------------------------------------------------------------------- #
# Message handling (the testable heart of the bridge)
# --------------------------------------------------------------------------- #
async def handle_message(
    content: str,
    *,
    send: SendMessage,
    analyze: Callable[..., Awaitable[dict[str, Any]]] = analyze_pr_via_backend,
    backend_url: str = DEFAULT_BACKEND_URL,
    headers: Mapping[str, str] | None = None,
    memory_enabled: bool = True,
) -> str:
    """Turn an inbound room message into a reply and post it via ``send``.

    Returns the message that was sent (useful for tests). ``analyze`` is injectable
    so the flow can be tested without a live backend.
    """
    text = strip_leading_mentions(content)
    pr_number = extract_pr_number(text)

    if pr_number is None:
        await send(HELP_MESSAGE)
        return HELP_MESSAGE

    try:
        report = await analyze(
            pr_number,
            backend_url=backend_url,
            memory_enabled=memory_enabled,
            headers=headers,
        )
    except Exception as exc:  # noqa: BLE001 - report any backend/transport failure to the room
        logger.warning("Band bridge failed to analyze PR #%s: %s", pr_number, exc)
        message = f"Sorry — I couldn't analyze PR #{pr_number} ({type(exc).__name__})."
        await send(message)
        return message

    message = format_verdict_message(report)
    await send(message)
    return message


# --------------------------------------------------------------------------- #
# Live Band runtime (optional dependency)
# --------------------------------------------------------------------------- #
# Band's LangGraph adapter formats each room message as "[sender]: content"
# before appending it to state["messages"] (see the SDK's no-LLM graph example).
_SENDER_PATTERN = re.compile(r"^\[(?P<sender>[^\]]+)\]:\s*(?P<text>.*)$", re.DOTALL)


def parse_platform_message(message: Any) -> tuple[str, str]:
    """Split Band's ``"[sender]: content"`` format into ``(sender, text)``.

    Falls back to ``("", raw_text)`` when the prefix is absent.
    """
    raw = str(getattr(message, "content", message))
    match = _SENDER_PATTERN.match(raw)
    if not match:
        return "", raw
    return match.group("sender"), match.group("text")


def _band_credentials() -> tuple[str, str]:
    agent_id = os.getenv("BAND_AGENT_ID", "").strip()
    api_key = os.getenv("BAND_API_KEY", "").strip()
    if not agent_id or not api_key:
        from app.config import get_settings

        settings = get_settings()
        agent_id = agent_id or (settings.band_agent_id or "").strip()
        api_key = api_key or (settings.band_api_key or "").strip()
    if not agent_id or not api_key:
        raise BandCredentialsMissingError(
            "Band credentials missing: set BAND_AGENT_ID and BAND_API_KEY in .env"
        )
    return agent_id, api_key


def _backend_settings() -> tuple[str, dict[str, str]]:
    from app.config import get_settings

    settings = get_settings()
    backend_url = (
        os.getenv("DEJADEPLOY_BACKEND_URL", "").strip()
        or (settings.backend_url or "").strip()
        or DEFAULT_BACKEND_URL
    )
    headers = build_auth_headers(
        os.getenv("DEJADEPLOY_ADMIN_TOKEN") or settings.dejadeploy_admin_token,
        os.getenv("DEJADEPLOY_WEBHOOK_TOKEN") or settings.dejadeploy_webhook_token,
    )
    return backend_url, headers


def _tool_sender(tools: list[Any], mentions: list[str] | None = None) -> SendMessage:
    """Adapt Band's ``band_send_message`` tool into a simple ``send(content)`` callable."""
    send_message = next((t for t in tools if getattr(t, "name", "") == "band_send_message"), None)
    if send_message is None:
        async def _noop(content: str) -> None:
            logger.warning("No band_send_message tool available; dropping message: %s", content)

        return _noop

    payload_mentions = list(mentions or [])

    async def _send(content: str) -> None:
        await send_message.ainvoke({"content": content, "mentions": payload_mentions})

    return _send


def build_graph_factory(
    backend_url: str = DEFAULT_BACKEND_URL,
    headers: Mapping[str, str] | None = None,
    memory_enabled: bool = True,
):
    """Return a ``graph_factory(band_tools)`` for ``LangGraphAdapter``.

    The single graph node parses the latest room message, calls
    :func:`handle_message` (which hits ``POST /prs/{n}/analyze``) and posts the
    verdict straight through the ``band_send_message`` tool — no LLM is needed
    in the Band loop itself.
    """
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.graph import END, START, MessagesState, StateGraph

    checkpointer = InMemorySaver()

    def graph_factory(band_tools: list[Any]) -> Any:
        async def reply(state: MessagesState) -> dict[str, list[Any]]:
            messages = state.get("messages") or []
            if not messages:
                return {"messages": []}

            sender, raw_text = parse_platform_message(messages[-1])
            mentions = [sender] if sender else []
            await handle_message(
                raw_text,
                send=_tool_sender(band_tools, mentions=mentions),
                backend_url=backend_url,
                headers=headers,
                memory_enabled=memory_enabled,
            )
            return {"messages": []}

        builder = StateGraph(MessagesState)
        builder.add_node("reply", reply)
        builder.add_edge(START, "reply")
        builder.add_edge("reply", END)
        return builder.compile(checkpointer=checkpointer)

    return graph_factory


async def run_agent() -> None:
    """Connect to Band as the DéjàDeploy agent and serve until interrupted."""
    agent_id, api_key = _band_credentials()

    try:
        from band import Agent, configure_logging
        from band.adapters import LangGraphAdapter
    except ImportError as exc:  # pragma: no cover - depends on optional extra
        raise BandNotInstalledError(
            "Band SDK not installed. Install the optional extra: "
            'pip install -e ".[band]"'
        ) from exc

    configure_logging()
    backend_url, headers = _backend_settings()
    adapter = LangGraphAdapter(graph_factory=build_graph_factory(backend_url, headers))
    agent = Agent.create(adapter=adapter, agent_id=agent_id, api_key=api_key)
    logger.info("Band agent starting: id=%s backend=%s", agent_id, backend_url)
    await agent.run()


def main() -> None:
    """Entry point: ``python -m app.band_bridge``."""
    import asyncio

    try:
        asyncio.run(run_agent())
    except KeyboardInterrupt:  # pragma: no cover - interactive
        logger.info("Band agent stopped by user")
    except BandBridgeError as exc:
        logger.error("%s", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":  # pragma: no cover
    main()
