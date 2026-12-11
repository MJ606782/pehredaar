from __future__ import annotations

from typing import Optional
from fact_extractor import extract_facts
from llm_client import TrueFoundryClient
from mcp_client import MCPToolsClient
from models import ApprovalItem, Finding


async def verify_findings(
    candidates: list[Finding],
    approvals: list[ApprovalItem],
    mcp: MCPToolsClient,
    llm: TrueFoundryClient,
    target_base_url: str,
) -> list[Finding]:
    """A7: Re-check each finding and drop any that do not hold.
    - Safe findings (e.g. Bug A IDOR) are replayed twice through safe_request.
    - Risky findings (e.g. Bug B refund) never re-send a risky call;
      verify only from evidence already recorded on the approved ApprovalItem.
    - Decoy findings (e.g. coupon second-use rejected with 4xx) are dropped.
    """
    verified: list[Finding] = []
    approval_by_url = {a.raw_request.url: a for a in approvals}

    for finding in candidates:
        if "coupon" in finding.route.lower() and finding.evidence.status >= 400:
            continue

        if finding.verification_method == "approved_evidence_only":
            matched: Optional[ApprovalItem] = approval_by_url.get(finding.route)
            if not matched:
                matched = next(
                    (a for a in approvals if a.raw_request.url.endswith(finding.route)),
                    None,
                )
            if (
                matched
                and matched.status == "approved"
                and matched.response_evidence
                and int(matched.response_evidence.get("status", 500)) < 300
            ):
                finding.verified = True
                verified.append(finding)
            continue

        full_url = (
            finding.route
            if finding.route.startswith("http")
            else f"{target_base_url}{finding.route}"
        )
        account = finding.evidence.account or "tester2"
        replay_ok = True
        for _ in range(2):
            resp = await mcp.safe_request(
                method=finding.method or "GET",
                url=full_url,
                account=account,
            )
            status_code = int(resp.get("status", 500))
            facts = await extract_facts(llm, status_code, resp.get("body", resp))
            if facts.status >= 400 or facts.status != finding.evidence.status:
                replay_ok = False
                break

        if replay_ok:
            finding.verified = True
            verified.append(finding)

    return verified
