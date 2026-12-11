# Pehredaar Tools Server (`tools/`) — Puneeth (S2–S4)

FastMCP + FastAPI tools server exposing the 6 Pehredaar security tools with hardened `scope.yaml` enforcement, `X-Gateway-Secret` authentication, 5 req/s rate limiting, and Supabase `blocked` table logging.

## Setup

```bash
cd tools
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS/Git Bash: source .venv/bin/activate
pip install -r requirements.txt
```

Set required environment variables in root `.env` (or `tools/.env`):
- `X_GATEWAY_SECRET` — shared secret with TrueFoundry MCP Gateway (`G3`) and `agent/`
- `TARGET_BASE_URL` — `https://triplite-pehredaar.vercel.app`
- `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` — for logging to `blocked`, `findings`, `tickets`, `approvals`

## Run Locally

```bash
uvicorn server:app --host 0.0.0.0 --port 8001
```

- FastMCP Streamable HTTP endpoint (for TrueFoundry MCP Gateway): `POST /mcp`
- Direct HTTP tool endpoints (for `agent/mcp_client.py`): `POST /tools/{tool_name}`
- Health check: `GET /health`

## Expose Public URL (S3)

Option A — Quick dev tunnel:
```bash
cloudflared tunnel --url http://localhost:8001
```
Register `<tunnel-url>/mcp` in TrueFoundry MCP Gateway with header `X-Gateway-Secret`.

Option B — Render deploy:
Use `tools/render.yaml` with root directory `tools` (or repo root) and set `X_GATEWAY_SECRET`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` in Render environment variables.

## Approvals (`risky_request`, `file_ticket_high`)

Approval is checked on this server and never trusted from the caller. There is no `approved` flag, and no approval header is accepted. Both tools require `run_id`. The first call, without `approval_id`, inserts a `pending` row in the Supabase `approvals` table and returns its `approval_id`. If the insert fails, or Supabase is not configured, it returns an error and nothing is queued. A human then approves or rejects the row on the report page. That page is the only writer of `status` and `decided_at`. To execute, the caller repeats the same call with `approval_id`. The server reads the row and runs the call only if all of these hold: the status is `approved`, the tool matches, the row is less than 15 minutes old, the stored method, canonical URL and body equal this call's, and the row has not been used before. It then sets `response_evidence` to `{"executing": true}` with one atomic conditional update, so the row can't be used twice. After the call it stores the real result there. Any failed check returns `{"blocked": true, "reason": ...}` and does nothing.

## Run Unit Tests (S2 & S4)

```bash
pytest tests/ -v
```
