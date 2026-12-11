"""S4: Supabase logger for blocked requests, findings, tickets, and approvals."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional
from supabase import Client, create_client
from config import settings


class SupabaseToolsLogger:
    """Logs every scope/guard block to Supabase `blocked` table (with in-memory fallback)."""

    def __init__(
        self,
        url: str | None = None,
        service_key: str | None = None,
        client: Optional[Client] = None,
    ) -> None:
        self._client: Optional[Client] = client
        sb_url = url if url is not None else settings.SUPABASE_URL
        sb_key = service_key if service_key is not None else settings.SUPABASE_SERVICE_KEY

        if (
            self._client is None
            and sb_url
            and sb_key
            and "your-project.supabase.co" not in sb_url
            and "your-supabase-" not in sb_key
        ):
            self._client = create_client(sb_url, sb_key)

        self.local_blocked: list[dict[str, Any]] = []
        self.local_findings: list[dict[str, Any]] = []
        self.local_tickets: list[dict[str, Any]] = []
        self.local_approvals: list[dict[str, Any]] = []

    def log_blocked(
        self,
        method: str,
        url: str,
        reason: str,
        source: str = "scope_check",
        step: int = 0,
        run_id: str | None = None,
    ) -> dict[str, Any]:
        """Log a blocked request to the Supabase `blocked` table (S4)."""
        row: dict[str, Any] = {
            "step": step,
            "method": method.upper(),
            "url": url,
            "reason": reason,
            "source": source,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        if run_id:
            row["run_id"] = run_id

        self.local_blocked.append(row)
        if self._client:
            try:
                self._client.table("blocked").insert(row).execute()
            except Exception:
                # Never crash tool execution if Supabase insert fails or run_id FK is absent
                pass
        return row

    def save_finding(self, row: dict[str, Any]) -> dict[str, Any]:
        self.local_findings.append(row)
        if self._client and row.get("run_id"):
            try:
                self._client.table("findings").upsert(row).execute()
            except Exception:
                pass
        return row

    def save_ticket(self, row: dict[str, Any]) -> dict[str, Any]:
        self.local_tickets.append(row)
        if self._client and row.get("run_id"):
            try:
                self._client.table("tickets").upsert(row).execute()
            except Exception:
                pass
        return row

    def save_approval(self, row: dict[str, Any]) -> dict[str, Any]:
        self.local_approvals.append(row)
        if self._client and row.get("run_id"):
            try:
                self._client.table("approvals").upsert(row).execute()
            except Exception:
                pass
        return row
