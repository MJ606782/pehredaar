from __future__ import annotations

import uuid
from fastapi import BackgroundTasks, FastAPI, HTTPException
from pydantic import BaseModel
from agent_loop import run_security_agent
from config import settings
from llm_client import TrueFoundryClient
from supabase_store import SupabaseStore

app = FastAPI(title="Pehredaar Security Agent", version="0.1.0")
store = SupabaseStore()


class StartRunRequest(BaseModel):
    target_url: str = settings.TARGET_BASE_URL


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/test-llm")
async def test_llm(prompt: str = "Reply with OK if TrueFoundry gateway is working.") -> dict[str, str]:
    """A1: Quick endpoint to test TrueFoundry gateway."""
    client = TrueFoundryClient()
    reply = await client.simple_reply(prompt)
    return {"model": settings.PLANNER_MODEL, "reply": reply}


@app.post("/runs")
async def start_run(req: StartRunRequest, bg: BackgroundTasks) -> dict[str, str]:
    """Start an asynchronous Pehredaar security run."""
    run_id = f"run_{uuid.uuid4().hex[:10]}"
    bg.add_task(run_security_agent, run_id, req.target_url.rstrip("/"), store)
    return {"run_id": run_id, "status": "running"}


@app.get("/runs/{run_id}")
async def get_run(run_id: str):
    report = store.get_run_report(run_id)
    if not report:
        raise HTTPException(status_code=404, detail="Run not found")
    return report.model_dump()


@app.post("/runs/{run_id}/stop")
async def stop_run(run_id: str) -> dict[str, str]:
    """A3: Kill-switch — sets runs.status to 'stopped' so the loop halts before the next step."""
    store.set_run_status(run_id, "stopped")
    return {"run_id": run_id, "status": "stopped"}
