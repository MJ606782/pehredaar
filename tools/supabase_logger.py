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

    # ------------------------------------------------------------------
    # Approvals. This server only inserts pending rows and records evidence.
    # It NEVER writes `status` or `decided_at`: only the human report page does.
    # ------------------------------------------------------------------

    @property
    def has_client(self) -> bool:
        return self._client is not None

    def save_approval(self, row: dict[str, Any]) -> bool:
        """Insert a pending approval row. Returns True only if Supabase stored it."""
        if not self._client or not row.get("run_id"):
            return False
        try:
            self._client.table("approvals").insert(row).execute()
        except Exception:
            return False
        self.local_approvals.append(row)
        return True

    def get_approval(self, run_id: str, approval_id: str) -> Optional[dict[str, Any]]:
        """Read one approval row by run_id and id. None if missing or unreadable."""
        if not self._client:
            return None
        try:
            resp = (
                self._client.table("approvals")
                .select("*")
                .eq("run_id", run_id)
                .eq("id", approval_id)
                .limit(1)
                .execute()
            )
        except Exception:
            return None
        rows = resp.data or []
        return rows[0] if rows else None

    def claim_approval(self, run_id: str, approval_id: str, cutoff_iso: str) -> bool:
        """Atomically mark an approved, unused, unexpired row as executing.

        The WHERE clause does the check in the database, so two concurrent calls
        cannot both claim the same approval. True only if exactly one row changed.
        """
        if not self._client:
            return False
        try:
            resp = (
                self._client.table("approvals")
                .update({"response_evidence": {"executing": True}})
                .eq("run_id", run_id)
                .eq("id", approval_id)
                .eq("status", "approved")
                .is_("response_evidence", "null")
                .gte("created_at", cutoff_iso)
                .execute()
            )
        except Exception:
            return False
        return len(resp.data or []) == 1

    def record_approval_evidence(
        self, run_id: str, approval_id: str, evidence: dict[str, Any]
    ) -> bool:
        """Store the real result of an executed approval (response_evidence only)."""
        if not self._client:
            return False
        try:
            self._client.table("approvals").update({"response_evidence": evidence}).eq(
                "run_id", run_id
            ).eq("id", approval_id).execute()
        except Exception:
            return False
        return True
