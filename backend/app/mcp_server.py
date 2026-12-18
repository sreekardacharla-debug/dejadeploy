"""DéjàDeploy MCP server (stdio) — use DéjàDeploy from Claude Desktop, Cursor, or any MCP client.

This is a dependency-free implementation of the Model Context Protocol over stdio
(newline-delimited JSON-RPC 2.0). It exposes DéjàDeploy's live backend as MCP
tools so an AI coding assistant can:

* list demo pull requests / incidents / services,
* analyze a PR by number (``POST /prs/{n}/analyze``),
* analyze an arbitrary unified diff (``POST /analyze``),
* read a service's Hindsight mental models.

Run it from the ``backend/`` directory::

    python -m app.mcp_server

Claude Desktop / Cursor config (``claude_desktop_config.json`` / ``mcp.json``)::

    {
      "mcpServers": {
        "dejadeploy": {
          "command": "python",
          "args": ["-m", "app.mcp_server"],
          "cwd": "/absolute/path/to/dejadeploy/backend",
          "env": {
            "DEJADEPLOY_BACKEND_URL": "http://127.0.0.1:8000",
            "DEJADEPLOY_ADMIN_TOKEN": "<admin token>",
            "DEJADEPLOY_WEBHOOK_TOKEN": "<webhook token>"
          }
        }
      }
    }

The protocol layer (:func:`handle_jsonrpc`), tool schemas (:data:`TOOLS`) and tool
dispatcher (:func:`call_tool`) are pure functions and unit-tested in
``tests/test_mcp_server.py`` without starting a server.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from typing import Any, Callable, Mapping, TextIO

from app.band_bridge import build_auth_headers, format_verdict_message

logger = logging.getLogger(__name__)

SERVER_NAME = "dejadeploy"
SERVER_VERSION = "7.52.0"
DEFAULT_PROTOCOL_VERSION = "2024-11-05"
DEFAULT_BACKEND_URL = "http://127.0.0.1:8000"
HTTP_TIMEOUT_SEC = 60.0

# JSON-RPC 2.0 error codes
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603


class BackendToolError(RuntimeError):
    """Raised when the DéjàDeploy backend rejects a tool call."""

    def __init__(self, status_code: int, detail: str = "") -> None:
        suffix = f": {detail}" if detail else ""
        super().__init__(f"DéjàDeploy backend returned HTTP {status_code}{suffix}")
        self.status_code = status_code


# --------------------------------------------------------------------------- #
# Tool schemas (MCP tools/list)
# --------------------------------------------------------------------------- #
TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_services",
        "description": "List the services tracked by DéjàDeploy for the current organization.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "list_pull_requests",
        "description": "List the bundled demo pull requests available for analysis.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "list_incidents",
        "description": "List past production incidents stored in DéjàDeploy's incident memory.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "analyze_pr",
        "description": (
            "Analyze a pull request by number using Hindsight incident memory and return "
            "a risk verdict (risk level, score, warnings, similar incidents, reviewers)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "pr_number": {"type": "integer", "minimum": 1, "description": "Pull request number."},
                "memory_enabled": {
                    "type": "boolean",
                    "default": True,
                    "description": "Set false for the no-memory baseline comparison.",
                },
            },
            "required": ["pr_number"],
            "additionalProperties": False,
        },
    },
    {
        "name": "analyze_diff",
        "description": (
            "Analyze an arbitrary unified diff (e.g. `git diff`) for deployment risk using "
            "DéjàDeploy's incident memory."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "unified_diff": {"type": "string", "description": "Unified diff text."},
                "title": {"type": "string", "default": "MCP diff review"},
                "author": {"type": "string", "default": "mcp-client"},
                "service": {"type": "string", "description": "Optional service override."},
                "pr_number": {"type": "integer", "default": 0},
                "memory_enabled": {"type": "boolean", "default": True},
            },
            "required": ["unified_diff"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_service_mental_models",
        "description": "Return the Hindsight mental models for a service (what breaks it, go-to people, safe deploy windows).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "service": {"type": "string", "description": "Service name, e.g. payments-service."},
            },
            "required": ["service"],
            "additionalProperties": False,
        },
    },
]

_TOOL_SCHEMAS = {tool["name"]: tool["inputSchema"] for tool in TOOLS}


# --------------------------------------------------------------------------- #
# Configuration helpers
# --------------------------------------------------------------------------- #
def _settings_fallback() -> tuple[str, str, str]:
    """Read backend URL / tokens from app settings (used when env vars are unset)."""
    try:
        from app.config import get_settings

        settings = get_settings()
        return (
            (settings.backend_url or "").strip(),
            (settings.dejadeploy_admin_token or "").strip(),
            (settings.dejadeploy_webhook_token or "").strip(),
        )
    except Exception:  # pragma: no cover - settings unavailable
        return "", "", ""


def resolve_config(
    backend_url: str | None = None,
    admin_token: str | None = None,
    webhook_token: str | None = None,
) -> tuple[str, str, str]:
    """Resolve ``(backend_url, admin_token, webhook_token)`` from args → env → settings."""
    env_url = os.getenv("DEJADEPLOY_BACKEND_URL", "").strip()
    env_admin = os.getenv("DEJADEPLOY_ADMIN_TOKEN", "").strip()
    env_webhook = os.getenv("DEJADEPLOY_WEBHOOK_TOKEN", "").strip()

    if not (env_url and env_admin and env_webhook):
        file_url, file_admin, file_webhook = _settings_fallback()
        env_url = env_url or file_url
        env_admin = env_admin or file_admin
        env_webhook = env_webhook or file_webhook

    url = (backend_url or env_url or DEFAULT_BACKEND_URL).rstrip("/")
    return url, (admin_token or env_admin), (webhook_token or env_webhook)


def _first_org_token() -> str:
    """Return the first configured org token (accepted by both admin and analyze routes)."""
    raw = os.getenv("DEJADEPLOY_ORG_TOKENS", "").strip()
    if not raw:
        return ""
    pair = raw.split(",")[0]
    return pair.split(":", 1)[1].strip() if ":" in pair else ""


def _admin_headers(admin_token: str) -> dict[str, str]:
    headers = build_auth_headers(admin_token, None)
    if headers:
        return headers
    org_token = _first_org_token()
    return {"X-DejaDeploy-Token": org_token} if org_token else {}


def _analyze_headers(webhook_token: str) -> dict[str, str]:
    headers = build_auth_headers(webhook_token, None)
    if headers:
        return headers
    org_token = _first_org_token()
    return {"X-DejaDeploy-Token": org_token} if org_token else {}


# --------------------------------------------------------------------------- #
# Backend calls
# --------------------------------------------------------------------------- #
def _request_json(
    method: str,
    url: str,
    *,
    headers: Mapping[str, str],
    json_body: Mapping[str, Any] | None = None,
    client: Any = None,
) -> Any:
    def _send(http: Any) -> Any:
        response = http.request(method, url, json=json_body, headers=dict(headers), timeout=HTTP_TIMEOUT_SEC)
        if response.status_code >= 400:
            detail = ""
            try:
                detail = str(response.text)[:300]
            except Exception:  # pragma: no cover - defensive
                detail = ""
            raise BackendToolError(response.status_code, detail)
        return response.json()

    if client is not None:
        return _send(client)

    import httpx  # lazy import so importing this module has no network side effects

    with httpx.Client() as http:
        return _send(http)


def _format_result(payload: Any, *, markdown_verdict: bool = False) -> str:
    if markdown_verdict and isinstance(payload, Mapping) and payload.get("risk_level"):
        return format_verdict_message(payload)
    return json.dumps(payload, indent=2, ensure_ascii=False)


def call_tool(
    name: str,
    arguments: Mapping[str, Any] | None = None,
    *,
    backend_url: str | None = None,
    admin_token: str | None = None,
    webhook_token: str | None = None,
    client: Any = None,
) -> dict[str, Any]:
    """Execute an MCP tool and return an MCP ``CallToolResult`` dict.

    Unknown tools and backend/validation failures come back as ``isError: true``
    with a readable message rather than raising, matching the MCP contract.
    """
    args = dict(arguments or {})
    url, admin_tok, webhook_tok = resolve_config(backend_url, admin_token, webhook_token)

    def _ok(text: str) -> dict[str, Any]:
        return {"content": [{"type": "text", "text": text}], "isError": False}

    def _err(message: str) -> dict[str, Any]:
        return {"content": [{"type": "text", "text": message}], "isError": True}

    try:
        if name == "list_services":
            data = _request_json("GET", f"{url}/services", headers=_admin_headers(admin_tok), client=client)
            return _ok(_format_result(data))

        if name == "list_pull_requests":
            data = _request_json("GET", f"{url}/prs", headers=_admin_headers(admin_tok), client=client)
            return _ok(_format_result(data))

        if name == "list_incidents":
            data = _request_json("GET", f"{url}/incidents", headers=_admin_headers(admin_tok), client=client)
            return _ok(_format_result(data))

        if name == "analyze_pr":
            if "pr_number" not in args:
                return _err("Missing required argument: pr_number")
            try:
                pr_number = int(args["pr_number"])
            except (TypeError, ValueError):
                return _err("pr_number must be an integer")
            body = {"memory_enabled": bool(args.get("memory_enabled", True))}
            data = _request_json(
                "POST",
                f"{url}/prs/{pr_number}/analyze",
                headers=_admin_headers(admin_tok),
                json_body=body,
                client=client,
            )
            return _ok(_format_result(data, markdown_verdict=True))

        if name == "analyze_diff":
            diff = args.get("unified_diff")
            if not isinstance(diff, str) or not diff.strip():
                return _err("Missing required argument: unified_diff")
            body = {
                "pr_number": int(args.get("pr_number", 0) or 0),
                "title": str(args.get("title", "MCP diff review")),
                "author": str(args.get("author", "mcp-client")),
                "base_branch": str(args.get("base_branch", "main")),
                "unified_diff": diff,
                "memory_enabled": bool(args.get("memory_enabled", True)),
            }
            if args.get("service"):
                body["service"] = str(args["service"])
            data = _request_json(
                "POST",
                f"{url}/analyze",
                headers=_analyze_headers(webhook_tok),
                json_body=body,
                client=client,
            )
            return _ok(_format_result(data, markdown_verdict=True))

        if name == "get_service_mental_models":
            service = args.get("service")
            if not isinstance(service, str) or not service.strip():
                return _err("Missing required argument: service")
            data = _request_json(
                "GET",
                f"{url}/memory/mental-models/{service.strip()}",
                headers=_admin_headers(admin_tok),
                client=client,
            )
            return _ok(_format_result(data))

        return _err(f"Unknown tool: {name}")
    except BackendToolError as exc:
        return _err(str(exc))
    except Exception as exc:  # noqa: BLE001 - surface transport/validation failures to the MCP client
        logger.warning("MCP tool %s failed: %s", name, exc)
        return _err(f"Tool {name} failed: {type(exc).__name__}: {exc}")


# --------------------------------------------------------------------------- #
# JSON-RPC / MCP protocol layer
# --------------------------------------------------------------------------- #
def _error(message_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": message_id, "error": {"code": code, "message": message}}


def _result(message_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": message_id, "result": result}


def handle_jsonrpc(
    message: Any,
    *,
    backend_url: str | None = None,
    admin_token: str | None = None,
    webhook_token: str | None = None,
    client: Any = None,
    tool_caller: Callable[..., dict[str, Any]] = call_tool,
) -> dict[str, Any] | None:
    """Handle one JSON-RPC message and return the response (``None`` for notifications)."""
    if not isinstance(message, Mapping) or not isinstance(message.get("method"), str):
        return _error(message.get("id") if isinstance(message, Mapping) else None, INVALID_REQUEST, "Invalid Request")

    method: str = message["method"]
    params = message.get("params") or {}
    has_id = "id" in message
    message_id = message.get("id")

    # Notifications (no id) never receive a response.
    if not has_id:
        return None

    if method == "initialize":
        requested = params.get("protocolVersion") if isinstance(params, Mapping) else None
        protocol = requested if isinstance(requested, str) and requested else DEFAULT_PROTOCOL_VERSION
        return _result(
            message_id,
            {
                "protocolVersion": protocol,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            },
        )

    if method == "ping":
        return _result(message_id, {})

    if method == "tools/list":
        return _result(message_id, {"tools": TOOLS})

    if method == "tools/call":
        if not isinstance(params, Mapping):
            return _error(message_id, INVALID_PARAMS, "Invalid params")
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(name, str) or name not in _TOOL_SCHEMAS:
            return _error(message_id, INVALID_PARAMS, f"Unknown tool: {name}")
        if not isinstance(arguments, Mapping):
            return _error(message_id, INVALID_PARAMS, "arguments must be an object")
        tool_result = tool_caller(
            name,
            arguments,
            backend_url=backend_url,
            admin_token=admin_token,
            webhook_token=webhook_token,
            client=client,
        )
        return _result(message_id, tool_result)

    return _error(message_id, METHOD_NOT_FOUND, f"Method not found: {method}")


def serve_stdio(
    input_stream: TextIO | None = None,
    output_stream: TextIO | None = None,
    *,
    tool_caller: Callable[..., dict[str, Any]] = call_tool,
) -> None:
    """Read newline-delimited JSON-RPC messages from stdin and write responses to stdout."""
    reader = input_stream or sys.stdin
    writer = output_stream or sys.stdout

    for raw_line in reader:
        line = raw_line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            response: dict[str, Any] | None = _error(None, PARSE_ERROR, "Parse error")
        else:
            try:
                response = handle_jsonrpc(message, tool_caller=tool_caller)
            except Exception as exc:  # pragma: no cover - defensive
                logger.exception("Unhandled MCP error")
                response = _error(
                    message.get("id") if isinstance(message, Mapping) else None,
                    INTERNAL_ERROR,
                    str(exc),
                )
        if response is not None:
            writer.write(json.dumps(response, ensure_ascii=False) + "\n")
            writer.flush()


def main() -> None:
    """Entry point: ``python -m app.mcp_server``."""
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr)
    try:
        serve_stdio()
    except KeyboardInterrupt:  # pragma: no cover - interactive
        pass


if __name__ == "__main__":  # pragma: no cover
    main()
