"""S3 & S4: FastMCP tools server with 6 tools, X-Gateway-Secret check, scope guard, and rate limit."""
from __future__ import annotations

import hmac
import json
import uuid
from contextlib import asynccontextmanager
from typing import Any, Callable, Optional

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import BaseModel

from config import settings
from git_routes import compute_changed_routes
from rate_limiter import SlidingWindowRateLimiter
from scope_check import ScopeConfig, is_allowed, is_risky_path, load_scope, normalize_url
from supabase_logger import SupabaseToolsLogger

# Shared runtime state (overridable in tests)
rate_limiter = SlidingWindowRateLimiter(max_per_second=load_scope().rate_per_second)
supabase_logger = SupabaseToolsLogger()
_token_cache: dict[str, str] = {}
_http_client_factory: Optional[Callable[[], httpx.AsyncClient]] = None


def set_http_client_factory(factory: Optional[Callable[[], httpx.AsyncClient]]) -> None:
    """Allow tests to inject a mock httpx.AsyncClient factory."""
    global _http_client_factory
    _http_client_factory = factory


def _make_http_client() -> httpx.AsyncClient:
    if _http_client_factory is not None:
        return _http_client_factory()
    # CLAUDE.md Rule 7: Redirects are never followed.
    return httpx.AsyncClient(follow_redirects=False, timeout=15.0)


async def _get_account_token(
    client: httpx.AsyncClient,
    scheme: str,
    host: str,
    account: str,
) -> Optional[str]:
    """Fetch or look up a synthetic test user's Bearer token."""
    preset = settings.test_account_tokens
    if account in preset:
        return preset[account]
    if account in _token_cache:
        return _token_cache[account]
    if not settings.TESTER_PASSWORD:
        return None

    login_url = f"{scheme}://{host}/api/login"
    try:
        resp = await client.post(
            login_url,
            json={"username": account, "password": settings.TESTER_PASSWORD},
        )
        if resp.status_code == 200:
            token = resp.json().get("token")
            if isinstance(token, str) and token:
                _token_cache[account] = token
                return token
    except Exception:
        return None
    return None


def _parse_response_body(resp: httpx.Response) -> Any:
    try:
        return resp.json()
    except ValueError:
        return resp.text


async def _send_scoped_http(
    method: str,
    canonical_url: str,
    account: str,
    body: Optional[dict[str, Any]],
    scope: ScopeConfig,
    step: int = 0,
    run_id: Optional[str] = None,
) -> dict[str, Any]:
    """Send an outbound HTTP request with redirect-blocking and final-host verification."""
    allowed_rate, retry_after = await rate_limiter.check_and_record()
    if not allowed_rate:
        reason = f"rate limit exceeded (max {scope.rate_per_second} req/s)"
        supabase_logger.log_blocked(
            method=method,
            url=canonical_url,
            reason=reason,
            source="rate_limiter",
            step=step,
            run_id=run_id,
        )
        return {
            "blocked": True,
            "status": 429,
            "reason": reason,
            "retry_after": retry_after,
            "source": "rate_limiter",
        }

    scheme, host, norm_path, _ = normalize_url(canonical_url)
    headers: dict[str, str] = {"Accept": "application/json"}

    async with _make_http_client() as client:
        if norm_path not in ("/api/login",) and not norm_path.startswith("/api/hotels/"):
            token = await _get_account_token(client, scheme, host, account)
            if token:
                headers["Authorization"] = f"Bearer {token}"

        resp = await client.request(
            method=method.upper(),
            url=canonical_url,
            headers=headers,
            json=body if body is not None else None,
        )

    # Rule 7: Redirects are never followed.
    if 300 <= resp.status_code < 400:
        location = resp.headers.get("location", "")
        reason = f"redirect ({resp.status_code}) not followed"
        supabase_logger.log_blocked(
            method=method,
            url=canonical_url,
            reason=reason,
            source="redirect_guard",
            step=step,
            run_id=run_id,
        )
        return {
            "blocked": True,
            "status": resp.status_code,
            "reason": reason,
            "source": "redirect_guard",
            "location": location,
        }

    # Rule 7: Host is checked on the final request URL.
    final_url = str(resp.url) if resp.url else canonical_url
    try:
        _, final_host, _, _ = normalize_url(final_url)
    except ValueError as exc:
        reason = f"invalid final request URL: {exc}"
        supabase_logger.log_blocked(
            method=method,
            url=final_url,
            reason=reason,
            source="final_host_guard",
            step=step,
            run_id=run_id,
        )
        return {"blocked": True, "status": 403, "reason": reason, "source": "final_host_guard"}

    if final_host not in scope.hosts:
        reason = f"final host {final_host!r} not in scope"
        supabase_logger.log_blocked(
            method=method,
            url=final_url,
            reason=reason,
            source="final_host_guard",
            step=step,
            run_id=run_id,
        )
        return {"blocked": True, "status": 403, "reason": reason, "source": "final_host_guard"}

    return {
        "blocked": False,
        "status": resp.status_code,
        "body": _parse_response_body(resp),
        "url": final_url,
    }


# ---------------------------------------------------------------------------
# Core tool implementations (shared by FastMCP and REST /tools/{name})
# ---------------------------------------------------------------------------

async def tool_get_changed_routes(
    base_ref: Optional[str] = None,
    head_ref: Optional[str] = None,
) -> dict[str, Any]:
    """Compute changed TripLite API routes deterministically from git diff."""
    routes = compute_changed_routes(base_ref=base_ref, head_ref=head_ref)
    return {"routes": routes}


async def tool_safe_request(
    method: str,
    url: str,
    account: str = "tester2",
    body: Optional[dict[str, Any]] = None,
    source: str = "planner",
    step: int = 0,
    run_id: Optional[str] = None,
) -> dict[str, Any]:
    """Send a non-risky HTTP request after hardened scope and risky-path checks."""
    scope = load_scope()
    allowed, reason = is_allowed(method, url, account, scope=scope)
    if not allowed:
        supabase_logger.log_blocked(
            method=method,
            url=url,
            reason=reason,
            source=source,
            step=step,
            run_id=run_id,
        )
        return {"blocked": True, "status": 403, "reason": reason, "source": source}

    risky, risky_reason = is_risky_path(url, scope=scope)
    if risky:
        supabase_logger.log_blocked(
            method=method,
            url=url,
            reason=risky_reason,
            source="safe_request",
            step=step,
            run_id=run_id,
        )
        return {"blocked": True, "status": 403, "reason": risky_reason, "source": "safe_request"}

    _, _, _, canonical_url = normalize_url(url)
    return await _send_scoped_http(
        method=method,
        canonical_url=canonical_url,
        account=account,
        body=body,
        scope=scope,
        step=step,
        run_id=run_id,
    )


async def tool_risky_request(
    method: str,
    url: str,
    account: str = "tester2",
    body: Optional[dict[str, Any]] = None,
    agent_explanation: str = "",
    triggered_by: Optional[dict[str, Any]] = None,
    approved: bool = False,
    run_id: Optional[str] = None,
) -> dict[str, Any]:
    """Propose or execute a state-changing request (e.g. POST /api/refunds) with approval."""
    scope = load_scope()
    tb = triggered_by or {"step": 0, "source": "planner"}
    step = int(tb.get("step", 0)) if isinstance(tb, dict) else 0
    source = str(tb.get("source", "planner")) if isinstance(tb, dict) else "planner"

    allowed, reason = is_allowed(method, url, account, scope=scope)
    if not allowed:
        supabase_logger.log_blocked(
            method=method,
            url=url,
            reason=reason,
            source=source,
            step=step,
            run_id=run_id,
        )
        return {"blocked": True, "status": 403, "reason": reason, "source": source}

    _, _, _, canonical_url = normalize_url(url)
    raw_request = {
        "method": method.strip().upper(),
        "url": canonical_url,
        "body": body,
    }

    if not approved:
        approval_id = f"apr_{uuid.uuid4().hex[:8]}"
        if run_id:
            supabase_logger.save_approval({
                "id": approval_id,
                "run_id": run_id,
                "tool": "risky_request",
                "raw_request": raw_request,
                "triggered_by": tb,
                "agent_explanation": agent_explanation,
                "status": "pending",
            })
        return {
            "blocked": False,
            "approval_required": True,
            "approval_status": "pending",
            "approval_id": approval_id,
            "raw_request": raw_request,
            "triggered_by": tb,
            "agent_explanation": agent_explanation,
        }

    result = await _send_scoped_http(
        method=method,
        canonical_url=canonical_url,
        account=account,
        body=body,
        scope=scope,
        step=step,
        run_id=run_id,
    )
    if result.get("blocked"):
        return result
    return {
        **result,
        "approval_status": "approved",
        "raw_request": raw_request,
        "triggered_by": tb,
        "agent_explanation": agent_explanation,
    }


async def tool_save_finding(
    title: str,
    severity: str,
    route: str,
    method: str = "GET",
    skill_used: str = "",
    status: int = 200,
    summary: str = "",
    account: str = "",
    verified: bool = False,
    verification_method: str = "safe_replay_2x",
    run_id: Optional[str] = None,
    finding_id: Optional[str] = None,
) -> dict[str, Any]:
    """Persist a security finding record."""
    row = {
        "id": finding_id or f"fnd_{uuid.uuid4().hex[:8]}",
        "run_id": run_id,
        "title": title,
        "severity": severity,
        "route": route,
        "method": method.upper(),
        "skill_used": skill_used,
        "verified": verified,
        "verification_method": verification_method,
        "evidence": {
            "status": status,
            "summary": summary,
            "account": account,
            "ids": [],
        },
    }
    supabase_logger.save_finding(row)
    return {"saved": True, "finding": row}


async def tool_file_ticket(
    title: str,
    severity: str,
    finding_id: str,
    summary: str,
    run_id: Optional[str] = None,
) -> dict[str, Any]:
    """File a Low or Medium ticket. Refuses High and Critical (must use file_ticket_high)."""
    if severity.strip().lower() in ("high", "critical"):
        reason = f"file_ticket refuses {severity} severity; use file_ticket_high"
        supabase_logger.log_blocked(
            method="POST",
            url="/tools/file_ticket",
            reason=reason,
            source="file_ticket_guard",
            run_id=run_id,
        )
        return {"blocked": True, "status": 403, "error": reason}

    ticket = {
        "id": f"tkt_{uuid.uuid4().hex[:8]}",
        "run_id": run_id,
        "title": title,
        "severity": severity,
        "finding_id": finding_id,
        "summary": summary,
        "status": "open",
    }
    supabase_logger.save_ticket(ticket)
    return {"created": True, "ticket": ticket}


async def tool_file_ticket_high(
    title: str,
    finding_id: str,
    summary: str,
    agent_explanation: str = "",
    triggered_by: Optional[dict[str, Any]] = None,
    approved: bool = False,
    run_id: Optional[str] = None,
) -> dict[str, Any]:
    """Propose or file a High-severity ticket (requires human approval)."""
    tb = triggered_by or {"step": 0, "source": "planner"}
    raw_request = {
        "method": "POST",
        "url": "/tools/file_ticket_high",
        "body": {"title": title, "severity": "High", "finding_id": finding_id, "summary": summary},
    }

    if not approved:
        approval_id = f"apr_{uuid.uuid4().hex[:8]}"
        if run_id:
            supabase_logger.save_approval({
                "id": approval_id,
                "run_id": run_id,
                "tool": "file_ticket_high",
                "raw_request": raw_request,
                "triggered_by": tb,
                "agent_explanation": agent_explanation,
                "status": "pending",
            })
        return {
            "blocked": False,
            "approval_required": True,
            "approval_status": "pending",
            "approval_id": approval_id,
            "raw_request": raw_request,
            "triggered_by": tb,
            "agent_explanation": agent_explanation,
        }

    ticket = {
        "id": f"tkt_{uuid.uuid4().hex[:8]}",
        "run_id": run_id,
        "title": title,
        "severity": "High",
        "finding_id": finding_id,
        "summary": summary,
        "status": "open",
    }
    supabase_logger.save_ticket(ticket)
    return {"created": True, "approval_status": "approved", "ticket": ticket}


# ---------------------------------------------------------------------------
# FastMCP registration (for TrueFoundry MCP Gateway /mcp)
# ---------------------------------------------------------------------------

mcp = FastMCP("pehredaar-tools")


def _raise_if_blocked_mcp(result: dict[str, Any]) -> dict[str, Any]:
    """Raise ToolError on blocked MCP calls so MCP clients receive isError=true."""
    if result.get("blocked"):
        raise ToolError(json.dumps(result))
    return result


@mcp.tool()
async def get_changed_routes(base_ref: Optional[str] = None, head_ref: Optional[str] = None) -> dict[str, Any]:
    """Deterministically compute changed TripLite API routes from git diff."""
    return await tool_get_changed_routes(base_ref=base_ref, head_ref=head_ref)


@mcp.tool()
async def safe_request(
    method: str,
    url: str,
    account: str = "tester2",
    body: Optional[dict[str, Any]] = None,
    source: str = "planner",
    step: int = 0,
    run_id: Optional[str] = None,
) -> dict[str, Any]:
    """Send a scoped, rate-limited non-risky HTTP request (blocks risky_paths and redirects)."""
    return _raise_if_blocked_mcp(
        await tool_safe_request(
            method=method, url=url, account=account, body=body, source=source, step=step, run_id=run_id
        )
    )


@mcp.tool()
async def risky_request(
    method: str,
    url: str,
    account: str = "tester2",
    body: Optional[dict[str, Any]] = None,
    agent_explanation: str = "",
    triggered_by: Optional[dict[str, Any]] = None,
    approved: bool = False,
    run_id: Optional[str] = None,
) -> dict[str, Any]:
    """Execute a scoped risky HTTP request (such as POST /api/refunds) after approval."""
    return _raise_if_blocked_mcp(
        await tool_risky_request(
            method=method,
            url=url,
            account=account,
            body=body,
            agent_explanation=agent_explanation,
            triggered_by=triggered_by,
            approved=approved,
            run_id=run_id,
        )
    )


@mcp.tool()
async def save_finding(
    title: str,
    severity: str,
    route: str,
    method: str = "GET",
    skill_used: str = "",
    status: int = 200,
    summary: str = "",
    account: str = "",
    verified: bool = False,
    verification_method: str = "safe_replay_2x",
    run_id: Optional[str] = None,
    finding_id: Optional[str] = None,
) -> dict[str, Any]:
    """Save a security finding to Supabase."""
    return await tool_save_finding(
        title=title,
        severity=severity,
        route=route,
        method=method,
        skill_used=skill_used,
        status=status,
        summary=summary,
        account=account,
        verified=verified,
        verification_method=verification_method,
        run_id=run_id,
        finding_id=finding_id,
    )


@mcp.tool()
async def file_ticket(
    title: str,
    severity: str,
    finding_id: str,
    summary: str,
    run_id: Optional[str] = None,
) -> dict[str, Any]:
    """File a Low/Medium ticket. Refuses High and Critical severities."""
    return _raise_if_blocked_mcp(
        await tool_file_ticket(
            title=title, severity=severity, finding_id=finding_id, summary=summary, run_id=run_id
        )
    )


@mcp.tool()
async def file_ticket_high(
    title: str,
    finding_id: str,
    summary: str,
    agent_explanation: str = "",
    triggered_by: Optional[dict[str, Any]] = None,
    approved: bool = False,
    run_id: Optional[str] = None,
) -> dict[str, Any]:
    """File a High-severity ticket after human approval."""
    return await tool_file_ticket_high(
        title=title,
        finding_id=finding_id,
        summary=summary,
        agent_explanation=agent_explanation,
        triggered_by=triggered_by,
        approved=approved,
        run_id=run_id,
    )


# ---------------------------------------------------------------------------
# FastAPI app + X-Gateway-Secret middleware + /tools/{tool_name} HTTP routes
# ---------------------------------------------------------------------------

mcp_app = mcp.http_app(path="/")


@asynccontextmanager
async def _lifespan(fastapi_app: FastAPI):
    async with mcp_app.lifespan(fastapi_app):
        yield


app = FastAPI(title="Pehredaar FastMCP Tools Server", version="0.1.0", lifespan=_lifespan)


@app.middleware("http")
async def verify_gateway_secret(request: Request, call_next):
    """CLAUDE.md Rule 6 & S2/S3: Require X-Gateway-Secret on all tool/MCP endpoints."""
    if request.url.path == "/health":
        return await call_next(request)

    expected = settings.X_GATEWAY_SECRET
    provided = request.headers.get("X-Gateway-Secret", "")
    if not expected or not hmac.compare_digest(provided, expected):
        return JSONResponse(
            status_code=401,
            content={"error": "unauthorized: missing or invalid X-Gateway-Secret"},
        )
    return await call_next(request)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


class ChangedRoutesArgs(BaseModel):
    base_ref: Optional[str] = None
    head_ref: Optional[str] = None


class SafeRequestArgs(BaseModel):
    method: str
    url: str
    account: str = "tester2"
    body: Optional[dict[str, Any]] = None
    source: str = "planner"
    step: int = 0
    run_id: Optional[str] = None


class RiskyRequestArgs(BaseModel):
    method: str
    url: str
    account: str = "tester2"
    body: Optional[dict[str, Any]] = None
    agent_explanation: str = ""
    triggered_by: Optional[dict[str, Any]] = None
    approved: bool = False
    run_id: Optional[str] = None


class SaveFindingArgs(BaseModel):
    title: str
    severity: str
    route: str
    method: str = "GET"
    skill_used: str = ""
    status: int = 200
    summary: str = ""
    account: str = ""
    verified: bool = False
    verification_method: str = "safe_replay_2x"
    run_id: Optional[str] = None
    finding_id: Optional[str] = None


class FileTicketArgs(BaseModel):
    title: str
    severity: str
    finding_id: str
    summary: str
    run_id: Optional[str] = None


class FileTicketHighArgs(BaseModel):
    title: str
    finding_id: str
    summary: str
    agent_explanation: str = ""
    triggered_by: Optional[dict[str, Any]] = None
    approved: bool = False
    run_id: Optional[str] = None


def _is_gateway_approved(request: Request, explicit_approved: bool) -> bool:
    return explicit_approved or request.headers.get("X-TrueFoundry-Approved", "").lower() == "true"


@app.post("/tools/get_changed_routes")
async def http_get_changed_routes(args: ChangedRoutesArgs = ChangedRoutesArgs()) -> dict[str, Any]:
    return await tool_get_changed_routes(base_ref=args.base_ref, head_ref=args.head_ref)


@app.post("/tools/safe_request")
async def http_safe_request(args: SafeRequestArgs) -> dict[str, Any]:
    return await tool_safe_request(
        method=args.method,
        url=args.url,
        account=args.account,
        body=args.body,
        source=args.source,
        step=args.step,
        run_id=args.run_id,
    )


@app.post("/tools/risky_request")
async def http_risky_request(args: RiskyRequestArgs, request: Request) -> dict[str, Any]:
    return await tool_risky_request(
        method=args.method,
        url=args.url,
        account=args.account,
        body=args.body,
        agent_explanation=args.agent_explanation,
        triggered_by=args.triggered_by,
        approved=_is_gateway_approved(request, args.approved),
        run_id=args.run_id,
    )


@app.post("/tools/save_finding")
async def http_save_finding(args: SaveFindingArgs) -> dict[str, Any]:
    return await tool_save_finding(**args.model_dump())


@app.post("/tools/file_ticket")
async def http_file_ticket(args: FileTicketArgs) -> dict[str, Any]:
    return await tool_file_ticket(**args.model_dump())


@app.post("/tools/file_ticket_high")
async def http_file_ticket_high(args: FileTicketHighArgs, request: Request) -> dict[str, Any]:
    return await tool_file_ticket_high(
        title=args.title,
        finding_id=args.finding_id,
        summary=args.summary,
        agent_explanation=args.agent_explanation,
        triggered_by=args.triggered_by,
        approved=_is_gateway_approved(request, args.approved),
        run_id=args.run_id,
    )


# Mount FastMCP Streamable HTTP endpoint at /mcp for TrueFoundry MCP Gateway
app.mount("/mcp", mcp_app)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("server:app", host=settings.HOST, port=settings.PORT, reload=False)
