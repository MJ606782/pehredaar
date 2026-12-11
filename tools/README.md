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

## Run Unit Tests (S2 & S4)

```bash
pytest tests/ -v
```
