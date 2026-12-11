"""S2, S3, S4: Integration & unit tests for FastMCP tools server, secret check, redirects, rate limit, and Supabase block logging."""
from __future__ import annotations

import sys
from pathlib import Path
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


def test_risky_request_pauses_without_approval_and_executes_when_approved():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=201,
            json={"id": 10, "booking_id": 41, "amount": 9000, "requested_by": 1},
        )

    transport = httpx.MockTransport(handler)
    server.set_http_client_factory(lambda: httpx.AsyncClient(transport=transport, follow_redirects=False))

    with TestClient(server.app) as client:
        headers = {"X-Gateway-Secret": "test-gateway-secret"}
        base_payload = {
            "method": "POST",
            "url": "https://triplite-pehredaar.vercel.app/api/refunds",
            "account": "tester1",
            "body": {"booking_id": 41, "amount": 9000},
            "agent_explanation": "Test refund above paid amount (Bug B)",
            "triggered_by": {"step": 4, "source": "planner"},
        }

        # Without approval: pauses, does not call TripLite
        pending = client.post("/tools/risky_request", headers=headers, json=base_payload).json()
        assert pending["approval_required"] is True
        assert pending["approval_status"] == "pending"
        assert pending["raw_request"]["method"] == "POST"
        assert pending["raw_request"]["body"] == {"booking_id": 41, "amount": 9000}

        # With approval: executes against TripLite
        approved = client.post(
            "/tools/risky_request",
            headers=headers,
            json={**base_payload, "approved": True},
        ).json()
        assert approved["blocked"] is False
        assert approved["approval_status"] == "approved"
        assert approved["status"] == 201
        assert approved["body"]["amount"] == 9000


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

