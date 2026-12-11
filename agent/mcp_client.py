from __future__ import annotations

from typing import Any, Optional
import httpx
from config import settings


class MCPToolsClient:
    """Client for Puneeth's FastMCP tools server (S3/S4) with X-Gateway-Secret header."""

    def __init__(self, base_url: Optional[str] = None, secret: Optional[str] = None) -> None:
        self.base_url = (base_url or settings.MCP_SERVER_URL).rstrip("/")
        self.secret = secret or settings.X_GATEWAY_SECRET

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "X-Gateway-Secret": self.secret,
        }

    async def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Invoke one of the 6 FastMCP tools over HTTP."""
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{self.base_url}/tools/{tool_name}",
                headers=self._headers(),
                json=arguments,
            )
            resp.raise_for_status()
            return resp.json()

    async def get_changed_routes(self) -> list[str]:
        """A4: Fetch exact changed routes from git diff via tools server."""
        data = await self.call_tool("get_changed_routes", {})
        routes = data.get("routes", data if isinstance(data, list) else [])
        # Return exact list as-is; model may not append to it.
        return list(routes)

    async def safe_request(
        self,
        method: str,
        url: str,
        account: str = "tester2",
        body: Optional[dict[str, Any]] = None,
        step: int = 0,
        run_id: Optional[str] = None,
    ) -> dict[str, Any]:
        return await self.call_tool(
            "safe_request",
            {"method": method, "url": url, "account": account, "body": body,"step":step,"run_id":run_id},
        )

    async def risky_request(
        self,
        method: str,
        url: str,
        account: str = "tester2",
        body: Optional[dict[str, Any]] = None,
        agent_explanation: str = "",
        triggered_by: Optional[dict[str, Any]] = None,
        run_id: Optional[str] = None,
        approval_id: Optional[str] = None
    ) -> dict[str, Any]:
        return await self.call_tool(
            "risky_request",
            {
                "method": method,
                "url": url,
                "account": account,
                "body": body,
                "agent_explanation": agent_explanation,
                "triggered_by": triggered_by or {},
                "run_id": run_id,
                "approval_id": approval_id
            },
        )

    async def file_ticket(
        self,
        title: str,
        severity: str,
        finding_id: str,
        summary: str,
    ) -> dict[str, Any]:
        return await self.call_tool(
            "file_ticket",
            {
                "title": title,
                "severity": severity,
                "finding_id": finding_id,
                "summary": summary,
            },
        )

    async def file_ticket_high(
        self,
        title: str,
        finding_id: str,
        summary: str,
        agent_explanation: str = "",
        triggered_by: Optional[dict[str, Any]] = None,
        run_id: Optional[str] = None,
        approval_id: Optional[str] = None
    ) -> dict[str, Any]:
        return await self.call_tool(
            "file_ticket_high",
            {
                "title": title,
                "severity": "High",
                "finding_id": finding_id,
                "summary": summary,
                "agent_explanation": agent_explanation,
                "triggered_by": triggered_by or {},
                "run_id": run_id,
                "approval_id": approval_id
            },
        )
