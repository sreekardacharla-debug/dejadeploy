"""Tests for the dependency-free DéjàDeploy MCP stdio server."""

from __future__ import annotations

import io
import json

import pytest

from app import mcp_server
from app.mcp_server import (
    INVALID_PARAMS,
    INVALID_REQUEST,
    METHOD_NOT_FOUND,
    PARSE_ERROR,
    TOOLS,
    BackendToolError,
    call_tool,
    handle_jsonrpc,
    resolve_config,
    serve_stdio,
)


class _FakeResponse:
    def __init__(self, status_code: int, payload=None, text: str = "") -> None:
        self.status_code = status_code
        self._payload = payload if payload is not None else {}
        self.text = text or json.dumps(self._payload)

    def json(self):
        return self._payload


class _FakeClient:
    def __init__(self, response: _FakeResponse) -> None:
        self._response = response
        self.calls: list[dict] = []

    def request(self, method, url, *, json=None, headers=None, timeout=None):
        self.calls.append({"method": method, "url": url, "json": json, "headers": headers, "timeout": timeout})
        return self._response


_SAMPLE_REPORT = {
    "pr_number": 412,
    "risk_level": "CRITICAL",
    "risk_score": 95,
    "summary": "DB pool exhaustion risk.",
    "warnings": [{"severity": "critical", "title": "DB_POOL_MAX raises pool size"}],
    "similar_incidents": ["INC-2041"],
    "suggested_reviewers": ["ravi.k"],
}


# --------------------------------------------------------------------------- #
# Protocol handshake
# --------------------------------------------------------------------------- #
def test_initialize_returns_server_info_and_echoes_protocol() -> None:
    response = handle_jsonrpc(
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}
    )
    assert response is not None
    assert response["id"] == 1
    result = response["result"]
    assert result["protocolVersion"] == "2025-03-26"
    assert result["serverInfo"]["name"] == "dejadeploy"
    assert "tools" in result["capabilities"]


def test_initialize_defaults_protocol_when_missing() -> None:
    response = handle_jsonrpc({"jsonrpc": "2.0", "id": "init", "method": "initialize"})
    assert response is not None
    assert response["result"]["protocolVersion"] == mcp_server.DEFAULT_PROTOCOL_VERSION


def test_notification_gets_no_response() -> None:
    assert handle_jsonrpc({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None


def test_ping() -> None:
    assert handle_jsonrpc({"jsonrpc": "2.0", "id": 2, "method": "ping"}) == {
        "jsonrpc": "2.0",
        "id": 2,
        "result": {},
    }


# --------------------------------------------------------------------------- #
# tools/list & dispatch errors
# --------------------------------------------------------------------------- #
def test_tools_list_exposes_expected_tools() -> None:
    response = handle_jsonrpc({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
    assert response is not None
    names = [tool["name"] for tool in response["result"]["tools"]]
    assert names == [
        "list_services",
        "list_pull_requests",
        "list_incidents",
        "analyze_pr",
        "analyze_diff",
        "get_service_mental_models",
    ]
    for tool in TOOLS:
        assert tool["inputSchema"]["type"] == "object"
        assert tool["description"]


def test_unknown_method_returns_method_not_found() -> None:
    response = handle_jsonrpc({"jsonrpc": "2.0", "id": 4, "method": "resources/list"})
    assert response is not None
    assert response["error"]["code"] == METHOD_NOT_FOUND


def test_invalid_request_returns_invalid_request() -> None:
    response = handle_jsonrpc({"jsonrpc": "2.0", "id": 5})
    assert response is not None
    assert response["error"]["code"] == INVALID_REQUEST
    assert handle_jsonrpc("not a dict")["error"]["code"] == INVALID_REQUEST  # type: ignore[index]


def test_unknown_tool_returns_invalid_params() -> None:
    response = handle_jsonrpc(
        {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "nope", "arguments": {}}}
    )
    assert response is not None
    assert response["error"]["code"] == INVALID_PARAMS


# --------------------------------------------------------------------------- #
# Tool execution
# --------------------------------------------------------------------------- #
def test_list_services_calls_admin_endpoint_with_token() -> None:
    fake = _FakeClient(_FakeResponse(200, [{"id": "payments-service"}]))
    result = call_tool(
        "list_services",
        {},
        backend_url="http://localhost:8000",
        admin_token="adm-token",
        webhook_token="whk-token",
        client=fake,
    )
    assert result["isError"] is False
    assert "payments-service" in result["content"][0]["text"]
    call = fake.calls[0]
    assert call["method"] == "GET"
    assert call["url"] == "http://localhost:8000/services"
    assert call["headers"] == {"X-DejaDeploy-Token": "adm-token"}


def test_list_pull_requests_and_incidents() -> None:
    fake = _FakeClient(_FakeResponse(200, []))
    for tool_name, path in (("list_pull_requests", "/prs"), ("list_incidents", "/incidents")):
        result = call_tool(tool_name, {}, backend_url="http://b", admin_token="tok", client=fake)
        assert result["isError"] is False
        assert fake.calls[-1]["url"] == f"http://b{path}"


def test_analyze_pr_posts_body_and_formats_verdict() -> None:
    fake = _FakeClient(_FakeResponse(200, _SAMPLE_REPORT))
    result = call_tool(
        "analyze_pr",
        {"pr_number": 412, "memory_enabled": False},
        backend_url="http://b",
        admin_token="adm",
        client=fake,
    )
    assert result["isError"] is False
    text = result["content"][0]["text"]
    assert "PR #412 — CRITICAL (95/100)" in text
    assert "DB_POOL_MAX raises pool size" in text
    call = fake.calls[0]
    assert call["method"] == "POST"
    assert call["url"] == "http://b/prs/412/analyze"
    assert call["json"] == {"memory_enabled": False}
    assert call["headers"] == {"X-DejaDeploy-Token": "adm"}


def test_analyze_diff_uses_webhook_token() -> None:
    fake = _FakeClient(_FakeResponse(200, _SAMPLE_REPORT))
    result = call_tool(
        "analyze_diff",
        {"unified_diff": "--- a/x.py\n+++ b/x.py\n@@ -1 +1 @@\n-a\n+b", "title": "Hotfix", "service": "payments-service"},
        backend_url="http://b",
        admin_token="adm",
        webhook_token="whk",
        client=fake,
    )
    assert result["isError"] is False
    assert "PR #412 — CRITICAL (95/100)" in result["content"][0]["text"]
    call = fake.calls[0]
    assert call["url"] == "http://b/analyze"
    assert call["headers"] == {"X-DejaDeploy-Token": "whk"}
    assert call["json"]["title"] == "Hotfix"
    assert call["json"]["service"] == "payments-service"
    assert call["json"]["author"] == "mcp-client"


def test_get_service_mental_models() -> None:
    fake = _FakeClient(_FakeResponse(200, {"service": "payments-service", "models": []}))
    result = call_tool(
        "get_service_mental_models",
        {"service": "payments-service"},
        backend_url="http://b",
        admin_token="adm",
        client=fake,
    )
    assert result["isError"] is False
    assert fake.calls[0]["url"] == "http://b/memory/mental-models/payments-service"


def test_analyze_pr_requires_pr_number() -> None:
    fake = _FakeClient(_FakeResponse(200, _SAMPLE_REPORT))
    result = call_tool("analyze_pr", {}, backend_url="http://b", admin_token="adm", client=fake)
    assert result["isError"] is True
    assert "pr_number" in result["content"][0]["text"]
    assert fake.calls == []


def test_analyze_diff_requires_diff() -> None:
    result = call_tool("analyze_diff", {"unified_diff": "   "}, backend_url="http://b", webhook_token="whk")
    assert result["isError"] is True
    assert "unified_diff" in result["content"][0]["text"]


def test_unknown_tool_name_via_call_tool_flag_error() -> None:
    result = call_tool("does_not_exist", {})
    assert result["isError"] is True
    assert "Unknown tool" in result["content"][0]["text"]


def test_backend_error_becomes_tool_error() -> None:
    fake = _FakeClient(_FakeResponse(404, {"detail": "PR not found"}, text="PR not found"))
    result = call_tool(
        "analyze_pr", {"pr_number": 999}, backend_url="http://b", admin_token="adm", client=fake
    )
    assert result["isError"] is True
    assert "HTTP 404" in result["content"][0]["text"]


def test_backend_tool_error_carries_status_code() -> None:
    error = BackendToolError(503, "down")
    assert error.status_code == 503
    assert "HTTP 503" in str(error)


# --------------------------------------------------------------------------- #
# Configuration resolution
# --------------------------------------------------------------------------- #
def test_resolve_config_prefers_explicit_then_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEJADEPLOY_BACKEND_URL", "http://env:8000/")
    monkeypatch.setenv("DEJADEPLOY_ADMIN_TOKEN", "env-adm")
    monkeypatch.setenv("DEJADEPLOY_WEBHOOK_TOKEN", "env-whk")

    assert resolve_config() == ("http://env:8000", "env-adm", "env-whk")
    assert resolve_config(backend_url="http://arg", admin_token="arg-adm") == (
        "http://arg",
        "arg-adm",
        "env-whk",
    )


def test_org_token_fallback_for_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEJADEPLOY_ORG_TOKENS", "acme:org-tok-1,globex:org-tok-2")
    assert mcp_server._admin_headers("") == {"X-DejaDeploy-Token": "org-tok-1"}
    assert mcp_server._analyze_headers("") == {"X-DejaDeploy-Token": "org-tok-1"}


# --------------------------------------------------------------------------- #
# stdio loop
# --------------------------------------------------------------------------- #
def test_serve_stdio_handles_mixed_messages() -> None:
    incoming = "\n".join(
        [
            "not-json",
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
            "",
        ]
    )
    output = io.StringIO()
    serve_stdio(io.StringIO(incoming), output)
    responses = [json.loads(line) for line in output.getvalue().splitlines()]
    assert len(responses) == 3
    assert responses[0]["error"]["code"] == PARSE_ERROR
    assert responses[1]["id"] == 1
    assert responses[2]["id"] == 2
    assert len(responses[2]["result"]["tools"]) == 6


def test_serve_stdio_uses_injected_tool_caller() -> None:
    captured: dict = {}

    def fake_caller(name, arguments, **kwargs):
        captured["name"] = name
        captured["arguments"] = arguments
        return {"content": [{"type": "text", "text": "ok"}], "isError": False}

    incoming = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 9,
            "method": "tools/call",
            "params": {"name": "list_services", "arguments": {}},
        }
    )
    output = io.StringIO()
    serve_stdio(io.StringIO(incoming), output, tool_caller=fake_caller)
    response = json.loads(output.getvalue())
    assert response["id"] == 9
    assert response["result"]["content"][0]["text"] == "ok"
    assert captured["name"] == "list_services"
