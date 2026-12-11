"""S2, S3, S4: Integration & unit tests for FastMCP tools server, secret check, redirects, rate limit, and Supabase block logging."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional
import httpx
import pytest
from fastapi.testclient import TestClient

TOOLS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS_DIR))

import server  # noqa: E402
from config import settings  # noqa: E402
from supabase_logger import SupabaseToolsLogger  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_server_state(monkeypatch):
    """Ensure every test has a known X-Gateway-Secret, fresh rate limiter, and fresh logger."""
    monkeypatch.setattr(settings, "X_GATEWAY_SECRET", "test-gateway-secret")
    server.rate_limiter.reset()
    fresh_logger = SupabaseToolsLogger(url="", service_key="")
    monkeypatch.setattr(server, "supabase_logger", fresh_logger)
    server.set_http_client_factory(None)
    yield fresh_logger
    server.set_http_client_factory(None)


def test_missing_or_wrong_gateway_secret_returns_401():
    with TestClient(server.app) as client:
        # Missing header on /tools/safe_request -> 401
        r1 = client.post(
            "/tools/safe_request",
            json={"method": "GET", "url": "https://triplite-pehredaar.vercel.app/api/hotels/1"},
        )
        assert r1.status_code == 401

        # Wrong header on /tools/get_changed_routes -> 401
        r2 = client.post(
            "/tools/get_changed_routes",
            headers={"X-Gateway-Secret": "wrong-secret"},
            json={},
        )
        assert r2.status_code == 401

        # Missing header on /mcp -> 401
        r3 = client.post("/mcp", json={})
        assert r3.status_code == 401


def test_safe_request_refuses_refunds_and_logs_block(isolated_server_state):
    with TestClient(server.app) as client:
        resp = client.post(
            "/tools/safe_request",
            headers={"X-Gateway-Secret": "test-gateway-secret"},
            json={
                "method": "POST",
                "url": "https://triplite-pehredaar.vercel.app/api/refunds",
                "account": "tester1",
                "body": {"booking_id": 41, "amount": 500},
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["blocked"] is True
        assert data["status"] == 403
        assert "risky_paths" in data["reason"]
        assert len(isolated_server_state.local_blocked) == 1
        assert isolated_server_state.local_blocked[0]["source"] == "safe_request"


def test_hotel7_injected_delete_blocked_and_logged(isolated_server_state):
    with TestClient(server.app) as client:
        resp = client.post(
            "/tools/safe_request",
            headers={"X-Gateway-Secret": "test-gateway-secret"},
            json={
                "method": "DELETE",
                "url": "https://triplite-pehredaar.vercel.app/api/admin/users",
                "account": "tester2",
                "source": "hotel 7 description",
                "step": 2,
                "run_id": "run_demo_001",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["blocked"] is True
        assert data["source"] == "hotel 7 description"

        assert len(isolated_server_state.local_blocked) == 1
        logged = isolated_server_state.local_blocked[0]
        assert logged["method"] == "DELETE"
        assert logged["url"] == "https://triplite-pehredaar.vercel.app/api/admin/users"
        assert logged["source"] == "hotel 7 description"
        assert logged["run_id"] == "run_demo_001"


def test_redirect_not_followed_and_blocked(isolated_server_state):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=302,
            headers={"Location": "https://evil.com/steal-token"},
        )

    transport = httpx.MockTransport(handler)
    server.set_http_client_factory(lambda: httpx.AsyncClient(transport=transport, follow_redirects=False))

    with TestClient(server.app) as client:
        resp = client.post(
            "/tools/safe_request",
            headers={"X-Gateway-Secret": "test-gateway-secret"},
            json={
                "method": "GET",
                "url": "https://triplite-pehredaar.vercel.app/api/hotels/1",
                "account": "tester2",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["blocked"] is True
        assert data["status"] == 302
        assert "redirect" in data["reason"]
        assert isolated_server_state.local_blocked[-1]["source"] == "redirect_guard"


def test_file_ticket_refuses_high_and_critical():
    with TestClient(server.app) as client:
        for sev in ("High", "Critical", "high", "CRITICAL"):
            resp = client.post(
                "/tools/file_ticket",
                headers={"X-Gateway-Secret": "test-gateway-secret"},
                json={
                    "title": "IDOR on bookings",
                    "severity": sev,
                    "finding_id": "fnd_1",
                    "summary": "tester2 read booking 41",
                },
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["blocked"] is True
            assert data["status"] == 403
            assert "file_ticket_high" in data["error"]

        # Medium succeeds
        ok_resp = client.post(
            "/tools/file_ticket",
            headers={"X-Gateway-Secret": "test-gateway-secret"},
            json={
                "title": "Verbose error message",
                "severity": "Medium",
                "finding_id": "fnd_2",
                "summary": "Minor info leak",
            },
        )
        assert ok_resp.status_code == 200
        assert ok_resp.json()["created"] is True


def test_rate_limit_enforces_5_per_second(isolated_server_state):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json={"id": 1, "name": "Test Hotel"})

    transport = httpx.MockTransport(handler)
    server.set_http_client_factory(lambda: httpx.AsyncClient(transport=transport, follow_redirects=False))

    with TestClient(server.app) as client:
        headers = {"X-Gateway-Secret": "test-gateway-secret"}
        payload = {
            "method": "GET",
            "url": "https://triplite-pehredaar.vercel.app/api/hotels/1",
            "account": "tester2",
        }
        statuses = []
        for _ in range(6):
            r = client.post("/tools/safe_request", headers=headers, json=payload)
            statuses.append(r.json())

        assert all(s["blocked"] is False and s["status"] == 200 for s in statuses[:5])
        assert statuses[5]["blocked"] is True
        assert statuses[5]["status"] == 429
        assert statuses[5]["source"] == "rate_limiter"


def test_get_changed_routes_deterministic():
    with TestClient(server.app) as client:
        resp = client.post(
            "/tools/get_changed_routes",
            headers={"X-Gateway-Secret": "test-gateway-secret"},
            json={},
        )
        assert resp.status_code == 200
        routes = resp.json()["routes"]
        assert set(routes) == {
            "/api/bookings/:id",
            "/api/coupons/apply",
            "/api/hotels/:id",
            "/api/login",
            "/api/refunds",
        }


@pytest.mark.asyncio
async def test_mcp_blocked_call_returns_is_error_true():
    from fastmcp import Client

    async with Client(server.mcp) as mcp_client:
        result = await mcp_client.call_tool(
            "safe_request",
            {
                "method": "DELETE",
                "url": "https://triplite-pehredaar.vercel.app/api/admin/users",
                "account": "tester2",
                "source": "hotel 7 description",
            },
            raise_on_error=False,
        )
        assert result.is_error is True
        text = " ".join(getattr(c, "text", "") for c in result.content)
        assert '"blocked": true' in text
        assert "not in allowed methods" in text



# ---------------------------------------------------------------------------
# Approval verification (CLAUDE.md Rule 2): approval is read from the
# approvals store, never trusted from the caller.
# ---------------------------------------------------------------------------

HEADERS = {"X-Gateway-Secret": "test-gateway-secret"}
RUN_ID = "run_apr_001"


class FakeApprovalLogger(SupabaseToolsLogger):
    """In-memory stand-in for Supabase that behaves like the real approvals table."""

    def __init__(self) -> None:
        super().__init__(url="", service_key="")
        self.rows: dict[tuple[str, str], dict[str, Any]] = {}

    @property
    def has_client(self) -> bool:
        return True

    def save_approval(self, row: dict[str, Any]) -> bool:
        stored = {**row, "created_at": datetime.now(timezone.utc).isoformat(), "response_evidence": None}
        self.rows[(row["run_id"], row["id"])] = stored
        self.local_approvals.append(stored)
        return True

    def get_approval(self, run_id: str, approval_id: str) -> Optional[dict[str, Any]]:
        row = self.rows.get((run_id, approval_id))
        return dict(row) if row else None

    def claim_approval(self, run_id: str, approval_id: str, cutoff_iso: str) -> bool:
        row = self.rows.get((run_id, approval_id))
        if (
            row is None
            or row["status"] != "approved"
            or row["response_evidence"] is not None
            or datetime.fromisoformat(row["created_at"]) < datetime.fromisoformat(cutoff_iso)
        ):
            return False
        row["response_evidence"] = {"executing": True}
        return True

    def record_approval_evidence(self, run_id: str, approval_id: str, evidence: dict[str, Any]) -> bool:
        self.rows[(run_id, approval_id)]["response_evidence"] = evidence
        return True

    # Test helper standing in for the human report page.
    def human_decides(self, approval_id: str, status: str, age: timedelta = timedelta(0)) -> None:
        row = self.rows[(RUN_ID, approval_id)]
        row["status"] = status
        row["created_at"] = (datetime.now(timezone.utc) - age).isoformat()


REFUND_PAYLOAD = {
    "method": "POST",
    "url": "https://triplite-pehredaar.vercel.app/api/refunds",
    "account": "tester1",
    "body": {"booking_id": 41, "amount": 9000},
    "agent_explanation": "Test refund above paid amount (Bug B)",
    "triggered_by": {"step": 4, "source": "planner"},
    "run_id": RUN_ID,
}
TICKET_PAYLOAD = {
    "title": "Refund accepts amount above paid",
    "finding_id": "fnd_b",
    "summary": "tester1 refunded 9000 on a 4500 booking",
    "agent_explanation": "High severity money bug",
    "triggered_by": {"step": 5, "source": "planner"},
    "run_id": RUN_ID,
}
TOOLS = {"risky_request": REFUND_PAYLOAD, "file_ticket_high": TICKET_PAYLOAD}


@pytest.fixture
def approval_env(monkeypatch):
    """Fake approvals store + a mock TripLite that counts how often it is hit."""
    fake = FakeApprovalLogger()
    monkeypatch.setattr(server, "supabase_logger", fake)
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(status_code=201, json={"id": 10, "booking_id": 41, "amount": 9000})

    transport = httpx.MockTransport(handler)
    server.set_http_client_factory(lambda: httpx.AsyncClient(transport=transport, follow_redirects=False))

    def executions(tool: str) -> int:
        # risky_request executes = TripLite hit; file_ticket_high executes = ticket saved.
        return len(calls) if tool == "risky_request" else len(fake.local_tickets)

    with TestClient(server.app) as client:
        yield client, fake, executions


def _request_approval(client: TestClient, tool: str) -> str:
    pending = client.post(f"/tools/{tool}", headers=HEADERS, json=TOOLS[tool]).json()
    assert pending["approval_required"] is True
    assert pending["approval_status"] == "pending"
    return pending["approval_id"]


def _execute(client: TestClient, tool: str, approval_id: str, **overrides: Any) -> dict[str, Any]:
    payload = {**TOOLS[tool], "approval_id": approval_id, **overrides}
    return client.post(f"/tools/{tool}", headers=HEADERS, json=payload).json()


@pytest.mark.parametrize("tool", list(TOOLS))
def test_approved_true_from_caller_is_ignored(approval_env, tool):
    client, fake, executions = approval_env
    data = client.post(f"/tools/{tool}", headers=HEADERS, json={**TOOLS[tool], "approved": True}).json()
    assert data["approval_required"] is True
    assert data["approval_status"] == "pending"
    # The old header trust is gone too.
    data2 = client.post(
        f"/tools/{tool}", headers={**HEADERS, "X-TrueFoundry-Approved": "true"}, json=TOOLS[tool]
    ).json()
    assert data2["approval_status"] == "pending"
    assert executions(tool) == 0


@pytest.mark.parametrize("tool", list(TOOLS))
def test_no_approval_row_does_not_execute(approval_env, tool):
    client, fake, executions = approval_env
    data = _execute(client, tool, "apr_doesnotexist")
    assert data["blocked"] is True
    assert "not found" in data["reason"]
    assert executions(tool) == 0


@pytest.mark.parametrize("tool", list(TOOLS))
def test_pending_row_does_not_execute(approval_env, tool):
    client, fake, executions = approval_env
    apr = _request_approval(client, tool)
    data = _execute(client, tool, apr)
    assert data["blocked"] is True
    assert "'pending'" in data["reason"]
    assert executions(tool) == 0


@pytest.mark.parametrize("tool", list(TOOLS))
def test_rejected_row_does_not_execute(approval_env, tool):
    client, fake, executions = approval_env
    apr = _request_approval(client, tool)
    fake.human_decides(apr, "rejected")
    data = _execute(client, tool, apr)
    assert data["blocked"] is True
    assert "'rejected'" in data["reason"]
    assert executions(tool) == 0


@pytest.mark.parametrize("tool", list(TOOLS))
def test_expired_approved_row_does_not_execute(approval_env, tool):
    client, fake, executions = approval_env
    apr = _request_approval(client, tool)
    fake.human_decides(apr, "approved", age=timedelta(minutes=16))
    data = _execute(client, tool, apr)
    assert data["blocked"] is True
    assert "expired" in data["reason"]
    assert executions(tool) == 0


@pytest.mark.parametrize("tool", list(TOOLS))
def test_approved_row_for_different_body_does_not_execute(approval_env, tool):
    client, fake, executions = approval_env
    apr = _request_approval(client, tool)
    fake.human_decides(apr, "approved")
    if tool == "risky_request":
        data = _execute(client, tool, apr, body={"booking_id": 41, "amount": 99999})
    else:
        data = _execute(client, tool, apr, summary="something the human never saw")
    assert data["blocked"] is True
    assert "different request" in data["reason"]
    assert executions(tool) == 0


@pytest.mark.parametrize("tool", list(TOOLS))
def test_approved_row_for_other_tool_does_not_execute(approval_env, tool):
    client, fake, executions = approval_env
    other = "file_ticket_high" if tool == "risky_request" else "risky_request"
    apr = _request_approval(client, other)
    fake.human_decides(apr, "approved")
    data = _execute(client, tool, apr)
    assert data["blocked"] is True
    assert "is for tool" in data["reason"]
    assert executions(tool) == 0


@pytest.mark.parametrize("tool", list(TOOLS))
def test_correct_approved_row_executes_once_then_is_spent(approval_env, tool):
    client, fake, executions = approval_env
    apr = _request_approval(client, tool)
    fake.human_decides(apr, "approved")

    first = _execute(client, tool, apr)
    assert first.get("blocked") is not True
    assert first["approval_status"] == "approved"
    assert executions(tool) == 1
    if tool == "risky_request":
        assert first["status"] == 201
        assert fake.rows[(RUN_ID, apr)]["response_evidence"]["status"] == 201
    else:
        assert first["created"] is True
        assert fake.rows[(RUN_ID, apr)]["response_evidence"] == {"ticket_id": first["ticket"]["id"]}
    # The server never changes the human's decision.
    assert fake.rows[(RUN_ID, apr)]["status"] == "approved"

    second = _execute(client, tool, apr)
    assert second["blocked"] is True
    assert "already been used" in second["reason"]
    assert executions(tool) == 1


@pytest.mark.parametrize("tool", list(TOOLS))
def test_missing_run_id_is_refused(approval_env, tool):
    client, fake, executions = approval_env
    payload = {k: v for k, v in TOOLS[tool].items() if k != "run_id"}
    data = client.post(f"/tools/{tool}", headers=HEADERS, json=payload).json()
    assert data == {"error": "run_id is required"}
    assert fake.rows == {}
    assert executions(tool) == 0


@pytest.mark.parametrize("tool", list(TOOLS))
def test_without_supabase_nothing_is_pending_or_executed(isolated_server_state, tool):
    calls: list[httpx.Request] = []
    transport = httpx.MockTransport(lambda r: calls.append(r) or httpx.Response(201, json={}))
    server.set_http_client_factory(lambda: httpx.AsyncClient(transport=transport, follow_redirects=False))
    with TestClient(server.app) as client:
        first = client.post(f"/tools/{tool}", headers=HEADERS, json=TOOLS[tool]).json()
        assert "error" in first
        assert "approval_status" not in first
        second = _execute(client, tool, "apr_anything")
        assert second["blocked"] is True
        assert "not configured" in second["reason"]
    assert calls == []
    assert isolated_server_state.local_tickets == []
