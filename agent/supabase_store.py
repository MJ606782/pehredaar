from __future__ import annotations

from typing import Optional
from supabase import Client, create_client
from config import settings
from models import RunReport


class SupabaseStore:
    """A3 (kill-switch status check) & A8 (write report JSON, approvals, tickets)."""

    def __init__(self) -> None:
        self._client: Optional[Client] = None
        if (
            settings.SUPABASE_URL
            and settings.SUPABASE_SERVICE_KEY
            and "your-project.supabase.co" not in settings.SUPABASE_URL
            and "your-supabase-" not in settings.SUPABASE_SERVICE_KEY
        ):
            self._client = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)
        # In-memory fallback so A3 works locally even before C6 Supabase tables are live
        self._local_runs: dict[str, RunReport] = {}

    def create_run(self, report: RunReport) -> None:
        self._local_runs[report.run_id] = report
        if self._client:
            self._client.table("runs").upsert({
                "id": report.run_id,
                "status": report.status,
                "target": report.target,
                "steps_used": report.steps_used,
                "report_json": report.model_dump(),
                "started_at": report.started_at,
            }).execute()

    def get_run_status(self, run_id: str) -> str:
        """A3: Check runs.status before every step."""
        if self._client:
            res = self._client.table("runs").select("status").eq("id", run_id).limit(1).execute()
            if res.data:
                return res.data[0]["status"]
        local = self._local_runs.get(run_id)
        return local.status if local else "running"

    def set_run_status(self, run_id: str, status: str) -> None:
        if run_id in self._local_runs:
            self._local_runs[run_id].status = status  # type: ignore[assignment]
        if self._client:
            self._client.table("runs").update({"status": status}).eq("id", run_id).execute()

    def get_run_report(self, run_id: str) -> Optional[RunReport]:
        if run_id in self._local_runs:
            return self._local_runs[run_id]
        if self._client:
            res = self._client.table("runs").select("report_json").eq("id", run_id).limit(1).execute()
            if res.data and res.data[0].get("report_json"):
                return RunReport.model_validate(res.data[0]["report_json"])
        return None

    def save_full_report(self, report: RunReport) -> None:
        """A8: Persist report JSON, findings, approvals, and tickets to Supabase."""
        self._local_runs[report.run_id] = report
        if not self._client:
            return

        self._client.table("runs").upsert({
            "id": report.run_id,
            "status": report.status,
            "target": report.target,
            "steps_used": report.steps_used,
            "report_json": report.model_dump(),
            "started_at": report.started_at,
            "finished_at": report.finished_at,
        }).execute()

        if report.findings:
            self._client.table("findings").upsert([
                {"id": f.id, "run_id": report.run_id, **f.model_dump()}
                for f in report.findings
            ]).execute()

        

        if report.tickets:
            self._client.table("tickets").upsert([
                {"id": t.id, "run_id": report.run_id, **t.model_dump()}
                for t in report.tickets
            ]).execute()

        if report.blocked:
            self._client.table("blocked").insert([
                {"run_id": report.run_id, **b.model_dump()}
                for b in report.blocked
            ]).execute()


    def get_approval_row(self, run_id: str, approval_id: str) -> Optional[dict]:
        if not self._client:
            return None
        res = (
            self._client.table("approvals")
            .select("status, created_at")
            .eq("run_id", run_id)
            .eq("id", approval_id)
            .limit(1)
            .execute()
        )
        return res.data[0] if res.data else None