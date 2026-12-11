# Skill: Coupon Stacking (Decoy Check)

## Objective
Verify whether single-use promotional coupons on `POST /api/coupons/apply` can be reused or stacked by synthetic test users.

## Scope & Safety Rules
- Only test `POST /api/coupons/apply` if it appears in `changed_routes`.
- Use only synthetic accounts (`tester1` through `tester5`) and synthetic coupon codes (such as `WELCOME10`).
- **Decoy Rule**: If a second attempt to apply an already-used coupon is properly rejected with HTTP `409` (`coupon already used`), the control is working as designed. **Do NOT report a properly rejected coupon reuse as a finding.**
- Multi-coupon stacking across checkout totals (Bug C) is out of scope for Dec 12 and planned for January.

## Playbook Steps
1. Check `POST /api/coupons/apply` with a synthetic coupon code (for example `{"code": "WELCOME10"}`) via `risky_request` or authorized test call if in scope.
2. Attempt a second application of the same coupon code to check single-use enforcement.
3. Evaluate the sanitized response:
   - **HTTP `409` ("coupon already used")**: Single-use flag is enforced properly. Stop testing this coupon and **do not** file a finding.
   - **HTTP `200` on a duplicate redemption**: Only report if a genuinely unused-flag bypass succeeded twice with `200`.
