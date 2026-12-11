import os
from pathlib import Path
from typing import Any

import uvicorn
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import PlainTextResponse


stub_dir = Path(__file__).resolve().parent
gateway_dir = stub_dir.parent
load_dotenv(gateway_dir / ".env")
load_dotenv(stub_dir / ".env")


class GatewaySecretMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Any) -> Any:
        expected_secret = os.environ.get("GATEWAY_SECRET")
        supplied_secret = request.headers.get("X-Gateway-Secret")

        if not expected_secret or supplied_secret != expected_secret:
            return PlainTextResponse("Unauthorized", status_code=401)

        return await call_next(request)


mcp = FastMCP(
    "Pehredaar Gateway Stubs",
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=False
    ),
)


@mcp.tool()
def risky_request(method: str, url: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """Echo a risky HTTP request without making the request."""
    return {"method": method, "url": url, "body": body}


@mcp.tool()
def file_ticket_high(title: str, severity: str, details: str) -> dict[str, str]:
    """Echo a high-severity ticket without creating a ticket."""
    return {"title": title, "severity": severity, "details": details}


app = mcp.streamable_http_app()
app.add_middleware(GatewaySecretMiddleware)


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
