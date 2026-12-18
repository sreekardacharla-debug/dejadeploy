"""Tests for the Band AI room bridge (pure logic + backend call + message flow).

The live ``band`` SDK is an optional dependency; these tests never import it.
"""

from __future__ import annotations

import pytest

from app import band_bridge
from app.band_bridge import (
    HELP_MESSAGE,
    BackendAnalyzeError,
    BandCredentialsMissingError,
    analyze_pr_via_backend,
    build_auth_headers,
    extract_pr_number,
    format_verdict_message,
    handle_message,
    parse_platform_message,
    strip_leading_mentions,
)


# --------------------------------------------------------------------------- #
# extract_pr_number
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("review PR #412", 412),
        ("PR #415 please", 415),
        ("pr 42", 42),
        ("PR412", 412),
        ("#412", 412),
        ("@DejaDeploy SRE review PR #412", 412),
        ("deploy at 5pm", None),
        ("look at 123", None),
        ("no number here", None),
        ("", None),
    ],
)
def test_extract_pr_number(text: str, expected: int | None) -> None:
    assert extract_pr_number(text) == expected


def test_extract_pr_number_ignores_hashtag_word() -> None:
    assert extract_pr_number("#backend is broken") is None


# --------------------------------------------------------------------------- #
# strip_leading_mentions
# --------------------------------------------------------------------------- #
def test_strip_leading_mentions() -> None:
    assert strip_leading_mentions("@DejaDeploy review PR #412") == "review PR #412"
    assert strip_leading_mentions("@a @b.c-d hello") == "hello"
    assert strip_leading_mentions("plain text") == "plain text"
    assert strip_leading_mentions("") == ""


# --------------------------------------------------------------------------- #
# build_auth_headers
# --------------------------------------------------------------------------- #
def test_build_auth_headers_prefers_admin() -> None:
    assert build_auth_headers("adm", "whk") == {"X-DejaDeploy-Token": "adm"}


def test_build_auth_headers_falls_back_to_webhook() -> None:
    assert build_auth_headers("", "whk") == {"X-DejaDeploy-Token": "whk"}
    assert build_auth_headers(None, "whk") == {"X-DejaDeploy-Token": "whk"}


def test_build_auth_headers_ignores_placeholders() -> None:
    assert build_auth_headers("replace_me", "") == {}
    assert build_auth_headers("replace_me", "replace_me-123") == {}
    assert build_auth_headers(None, None) == {}


# --------------------------------------------------------------------------- #
# format_verdict_message
# --------------------------------------------------------------------------- #
def test_format_verdict_message_includes_report_fields() -> None:
    report = {
        "pr_number": 412,
        "risk_level": "CRITICAL",
        "risk_score": 95,
        "summary": "DB pool exhaustion risk.",
        "warnings": [
            {"severity": "critical", "title": "DB_POOL_MAX raises pool size"},
            {"severity": "medium", "title": "PgBouncer not updated"},
        ],
        "similar_incidents": ["INC-2041", "INC-1987"],
        "suggested_reviewers": ["ravi.k"],
        "deploy_window_advice": "Avoid Friday evening deploys.",
        "band_room_url": "https://band.ai/rooms/x",
    }

    message = format_verdict_message(report)

    assert "PR #412 — CRITICAL (95/100)" in message
    assert "DB pool exhaustion risk." in message
    assert "- [CRITICAL] DB_POOL_MAX raises pool size" in message
    assert "- [MEDIUM] PgBouncer not updated" in message
    assert "Similar incidents: INC-2041, INC-1987" in message
    assert "Suggested reviewers: @ravi.k" in message
    assert "Deploy window: Avoid Friday evening deploys." in message
    assert "Room: https://band.ai/rooms/x" in message


def test_format_verdict_message_minimal_report() -> None:
    message = format_verdict_message({"pr_number": 7, "risk_level": "LOW"})
    assert message == "PR #7 — LOW"


# --------------------------------------------------------------------------- #
# analyze_pr_via_backend
# --------------------------------------------------------------------------- #
class _FakeResponse:
    def __init__(self, status_code: int, payload: dict | None = None) -> None:
        self.status_code = status_code
        self._payload = payload or {}

    def json(self) -> dict:
        return self._payload


class _FakeClient:
    def __init__(self, response: _FakeResponse) -> None:
        self._response = response
        self.calls: list[dict] = []

    async def post(self, url, *, json=None, headers=None, timeout=None):
        self.calls.append({"url": url, "json": json, "headers": headers, "timeout": timeout})
        return self._response


@pytest.mark.asyncio
async def test_analyze_pr_via_backend_posts_expected_request() -> None:
    fake = _FakeClient(_FakeResponse(200, {"pr_number": 412, "risk_level": "HIGH"}))
    report = await analyze_pr_via_backend(
        412,
        backend_url="http://localhost:8000/",
        memory_enabled=False,
        headers={"X-DejaDeploy-Token": "tok"},
        client=fake,
    )

    assert report == {"pr_number": 412, "risk_level": "HIGH"}
    assert len(fake.calls) == 1
    call = fake.calls[0]
    assert call["url"] == "http://localhost:8000/prs/412/analyze"
    assert call["json"] == {"memory_enabled": False}
    assert call["headers"] == {"X-DejaDeploy-Token": "tok"}
    assert call["timeout"] == band_bridge.ANALYZE_TIMEOUT_SEC


@pytest.mark.asyncio
async def test_analyze_pr_via_backend_raises_on_non_200() -> None:
    fake = _FakeClient(_FakeResponse(404))
    with pytest.raises(BackendAnalyzeError) as excinfo:
        await analyze_pr_via_backend(999, client=fake)
    assert excinfo.value.status_code == 404
    assert excinfo.value.pr_number == 999


# --------------------------------------------------------------------------- #
# handle_message
# --------------------------------------------------------------------------- #
@pytest.mark.asyncio
async def test_handle_message_no_pr_sends_help() -> None:
    sent: list[str] = []

    async def send(content: str) -> None:
        sent.append(content)

    result = await handle_message("@DejaDeploy hello there", send=send)

    assert result == HELP_MESSAGE
    assert sent == [HELP_MESSAGE]


@pytest.mark.asyncio
async def test_handle_message_with_pr_posts_verdict() -> None:
    sent: list[str] = []
    captured: dict = {}

    async def send(content: str) -> None:
        sent.append(content)

    async def fake_analyze(pr_number, *, backend_url, memory_enabled, headers):
        captured["pr_number"] = pr_number
        captured["memory_enabled"] = memory_enabled
        captured["headers"] = headers
        return {
            "pr_number": pr_number,
            "risk_level": "CRITICAL",
            "risk_score": 95,
            "summary": "Matches INC-2041",
        }

    result = await handle_message(
        "@DejaDeploy review PR #412",
        send=send,
        analyze=fake_analyze,
        headers={"X-DejaDeploy-Token": "tok"},
        memory_enabled=True,
    )

    assert captured == {
        "pr_number": 412,
        "memory_enabled": True,
        "headers": {"X-DejaDeploy-Token": "tok"},
    }
    assert sent == [result]
    assert "PR #412 — CRITICAL (95/100)" in result
    assert "Matches INC-2041" in result


@pytest.mark.asyncio
async def test_handle_message_backend_failure_posts_error_not_crash() -> None:
    sent: list[str] = []

    async def send(content: str) -> None:
        sent.append(content)

    async def failing_analyze(*args, **kwargs):
        raise BackendAnalyzeError(500, 412)

    result = await handle_message("PR #412", send=send, analyze=failing_analyze)

    assert "couldn't analyze PR #412" in result
    assert "BackendAnalyzeError" in result
    assert sent == [result]


# --------------------------------------------------------------------------- #
# runtime guards
# --------------------------------------------------------------------------- #
def test_band_credentials_missing_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BAND_AGENT_ID", raising=False)
    monkeypatch.delenv("BAND_API_KEY", raising=False)
    with pytest.raises(BandCredentialsMissingError):
        band_bridge._band_credentials()


def test_band_credentials_read_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BAND_AGENT_ID", "agent-1")
    monkeypatch.setenv("BAND_API_KEY", "band_a_key")
    assert band_bridge._band_credentials() == ("agent-1", "band_a_key")


def test_backend_settings_uses_placeholders_safely(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEJADEPLOY_BACKEND_URL", "http://example:9000")
    monkeypatch.setenv("DEJADEPLOY_ADMIN_TOKEN", "replace_me")
    monkeypatch.setenv("DEJADEPLOY_WEBHOOK_TOKEN", "whk-real")
    url, headers = band_bridge._backend_settings()
    assert url == "http://example:9000"
    assert headers == {"X-DejaDeploy-Token": "whk-real"}


@pytest.mark.asyncio
async def test_tool_sender_noop_without_tool() -> None:
    sender = band_bridge._tool_sender([])
    # Should not raise, just log.
    assert await sender("hello") is None


@pytest.mark.asyncio
async def test_tool_sender_uses_band_send_message() -> None:
    recorded: list[dict] = []

    class _FakeTool:
        name = "band_send_message"

        async def ainvoke(self, payload: dict) -> None:
            recorded.append(payload)

    sender = band_bridge._tool_sender([_FakeTool()])
    await sender("verdict!")
    assert recorded == [{"content": "verdict!", "mentions": []}]


@pytest.mark.asyncio
async def test_tool_sender_passes_mentions() -> None:
    recorded: list[dict] = []

    class _FakeTool:
        name = "band_send_message"

        async def ainvoke(self, payload: dict) -> None:
            recorded.append(payload)

    sender = band_bridge._tool_sender([_FakeTool()], mentions=["@alice"])
    await sender("verdict!")
    assert recorded == [{"content": "verdict!", "mentions": ["@alice"]}]


# --------------------------------------------------------------------------- #
# parse_platform_message (Band's "[sender]: content" format)
# --------------------------------------------------------------------------- #
def test_parse_platform_message_splits_sender_and_text() -> None:
    class _Msg:
        content = "[alice]: @DejaDeploy review PR #412"

    assert parse_platform_message(_Msg()) == ("alice", "@DejaDeploy review PR #412")


def test_parse_platform_message_handles_multiline_and_fallback() -> None:
    class _Multi:
        content = "[bob]: line one\nline two"

    class _Plain:
        content = "just text"

    assert parse_platform_message(_Multi()) == ("bob", "line one\nline two")
    assert parse_platform_message(_Plain()) == ("", "just text")
    assert parse_platform_message("raw string") == ("", "raw string")
