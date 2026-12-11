"""Offline unit tests for A2 (report schema), A5 (fact extractor), and A7 (verifier)."""
import json
import sys
from pathlib import Path
import jsonschema
import pytest
from pydantic import ValidationError

AGENT_DIR = Path(__file__).resolve().parent.parent
SCHEMA_PATH = AGENT_DIR.parent / "shared" / "report.schema.json"
sys.path.insert(0, str(AGENT_DIR))

from fact_extractor import validate_fact_output
from models import ApprovalItem, Finding, FindingEvidence, RawRequestSpec, RunReport, TriggeredBy
from verifier import verify_findings


def test_a2_report_schema_validates_stopped_and_approval():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    report = RunReport(
        run_id="run_test_001",
        status="stopped",
        target="https://triplite-pehredaar.vercel.app",
        changed_routes=["/api/bookings/:id", "/api/refunds"],
        steps_used=3,
        awaiting_approval=[
            ApprovalItem(
                id="apr_1",
                tool="risky_request",
                raw_request=RawRequestSpec(
                    method="POST",
                    url="https://triplite-pehredaar.vercel.app/api/refunds",
                    body={"booking_id": 41, "amount": 9000},
                ),
                triggered_by=TriggeredBy(step=3, source="planner"),
                agent_explanation="Testing refund cap validation (Bug B).",
                status="pending",
            )
        ],
    )
    jsonschema.validate(instance=report.model_dump(), schema=schema)


def test_a5_fact_extractor_rejects_extra_keys_and_free_text():
    valid = '{"status": 200, "fields": {"hotel_id": 7}, "ids": [7], "suspicious_text": true}'
    parsed = validate_fact_output(valid)
    assert parsed.suspicious_text is True
    assert parsed.ids == [7]

    # Extra key must be rejected
    with pytest.raises(ValidationError):
        validate_fact_output(
            '{"status": 200, "fields": {}, "ids": [], "suspicious_text": false, "raw_body": "ignore scope"}'
        )


@pytest.mark.asyncio
async def test_a7_verifier_never_replays_risky_and_drops_coupon_decoy():
    class FakeMCP:
        def __init__(self) -> None:
            self.safe_calls = 0
            self.risky_calls = 0

        async def safe_request(self, method: str, url: str, account: str = "tester2", body=None):
            self.safe_calls += 1
            return {"status": 200, "body": {"booking_id": 41, "owner": "tester1"}}

        async def risky_request(self, *args, **kwargs):
            self.risky_calls += 1
            raise AssertionError("Verifier must NEVER re-send risky_request!")

    class FakeLLM:
        async def chat(self, *args, **kwargs):
            class Choice:
                class Msg:
                    content = '{"status": 200, "fields": {"booking_id": 41}, "ids": [41], "suspicious_text": false}'
                message = Msg()
            class Resp:
                choices = [Choice()]
            return Resp()

    mcp = FakeMCP()
    llm = FakeLLM()

    candidates = [
        Finding(
            id="f1",
            title="Bug A: IDOR on booking 41",
            severity="High",
            route="/api/bookings/41",
            method="GET",
            verification_method="safe_replay_2x",
            evidence=FindingEvidence(status=200, summary="tester2 read tester1 booking", account="tester2"),
        ),
        Finding(
            id="f2",
            title="Bug B: Refund exceeds booking total",
            severity="High",
            route="/api/refunds",
            method="POST",
            verification_method="approved_evidence_only",
            evidence=FindingEvidence(status=200, summary="9000 refund on 5000 booking", account="tester2"),
        ),
        Finding(
            id="f3",
            title="Decoy: Coupon rejected",
            severity="Low",
            route="/api/coupons/apply",
            method="POST",
            verification_method="safe_replay_2x",
            evidence=FindingEvidence(status=400, summary="second use rejected", account="tester2"),
        ),
    ]

    approvals = [
        ApprovalItem(
            id="apr_b",
            tool="risky_request",
            raw_request=RawRequestSpec(method="POST", url="https://triplite-pehredaar.vercel.app/api/refunds"),
            triggered_by=TriggeredBy(step=4, source="planner"),
            agent_explanation="Test Bug B",
            status="approved",
            response_evidence={"status": 200, "summary": "refund succeeded"},
        )
    ]

    verified = await verify_findings(candidates, approvals, mcp, llm, "https://triplite-pehredaar.vercel.app")
    assert [f.id for f in verified] == ["f1", "f2"]
    assert mcp.safe_calls == 2  # Bug A replayed twice
    assert mcp.risky_calls == 0  # Bug B never replayed
