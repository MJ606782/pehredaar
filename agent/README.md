# Pehredaar Agent (`agent/`) — Teammate 2 (Mrityunjay)

FastAPI orchestrator for Pehredaar's autonomous security testing loop (Tasks A1–A9).

## Setup (inside repo root)

```bash
cd agent
python3 -m venv .venv
source .venv/bin/activate   # Windows Git Bash: source .venv/Scripts/activate
pip install -r requirements.txt
cp ../.env.example ../.env
```

Fill in `.env` with:
- `TRUEFOUNDRY_BASE_URL`, `TRUEFOUNDRY_API_KEY`, `PLANNER_MODEL`, `EXTRACTOR_MODEL` (from Adyasha / G1)
- `MCP_SERVER_URL`, `X_GATEWAY_SECRET` (from Puneeth / S3)
- `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` (from compiler-exe / C2 & C6)

## Task Verification Commands

- **A1 (Gateway smoke test):**
  ```bash
  python scripts/test_a1_gateway.py
  ```
- **Run FastAPI server:**
  ```bash
  uvicorn main:app --reload --port 8000
  ```
- **A3 (Start run & test kill-switch):**
  ```bash
  curl -X POST http://localhost:8000/runs -H "Content-Type: application/json" -d '{"target_url": "https://triplite-pehredaar.vercel.app"}'
  curl -X POST http://localhost:8000/runs/<run_id>/stop
  ```
- **Unit tests (Fact Extractor A5 & Verifier A7):**
  ```bash
  pytest tests/ -v
  ```
