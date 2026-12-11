import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse


repository_dir = Path(__file__).resolve().parent.parent
load_dotenv(repository_dir / ".env")
load_dotenv(Path(__file__).resolve().parent / ".env")


class GatewaySecretMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Any) -> Any:
        if request.url.path == "/health":
            return await call_next(request)

        expected_secret = os.environ.get("GATEWAY_SECRET")
        supplied_secret = request.headers.get("X-Gateway-Secret")
        if not expected_secret or supplied_secret != expected_secret:
            return PlainTextResponse("Unauthorized", status_code=401)

        return await call_next(request)


mcp = FastMCP(
    "Pehredaar Tools",
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=False
    ),
)


@mcp.tool()
def get_changed_routes() -> dict[str, list[str]]:
    """Return the routes changed by the current branch."""
    return {"routes": []}


@mcp.tool()
def safe_request(method: str, url: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """Echo a safe HTTP request without making the request."""
    return {"method": method, "url": url, "body": body}


@mcp.tool()
def risky_request(method: str, url: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """Echo a risky HTTP request without making the request."""
    return {"method": method, "url": url, "body": body}


@mcp.tool()
def save_finding(title: str, severity: str, route: str, proof: str) -> dict[str, str]:
    """Echo a security finding for later report storage."""
    return {"title": title, "severity": severity, "route": route, "proof": proof}


@mcp.tool()
def file_ticket(title: str, details: str) -> dict[str, str]:
    """Echo a normal-severity ticket."""
    return {"title": title, "details": details}


@mcp.tool()
def file_ticket_high(title: str, severity: str, details: str) -> dict[str, str]:
    """Echo a high-severity ticket."""
    return {"title": title, "severity": severity, "details": details}


app = mcp.streamable_http_app()


async def health(request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


app.add_route("/health", health, methods=["GET"])
app.add_middleware(GatewaySecretMiddleware)
