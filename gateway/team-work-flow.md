# Pehredaar: work flow for all four members

From the Dec 6 context files (CLAUDE.md v2 and the member files). Each task's "Needs" column shows what it waits on.

## compiler-exe (app, report page, deck)

| Code | Task | Done when | Needs | Day |
| --- | --- | --- | --- | --- |
| C1 | **Claim `triplite-pehredaar` as the Vercel project name** (`triplite.vercel.app` is taken by a real site, so `scope.yaml` uses `triplite-pehredaar.vercel.app`). Then create the Next.js app in `triplite/` with Tailwind and shadcn/ui and connect the repo to Vercel | The home page loads on `triplite-pehredaar.vercel.app` | none | Sun Dec 6 |
| C2 | Create the Supabase project and the TripLite tables: users, hotels, bookings, refunds, coupons. Seed tester1 to tester5, hotels including **id 7 and id 9**, and bookings including **booking 41, owned by tester1** (used by Bug A and injection 2). All data is synthetic | Rows show in the Supabase dashboard | none | Sun Dec 6 |
| C3 | Write `shared/api-list.md` (copy the Contract 1 table from CLAUDE.md, then add request and response shapes) | The team has agreed it | none | Sun Dec 6 |
| C4 | Build `/api/login`, `/api/hotels/:id` (hotels 7 and 9 carry the two injections) and `/api/bookings/:id` with **Bug A** | Logged in as tester2, you can fetch tester1's booking 41 | C2 | Mon Dec 7 |
| C5 | Build `/api/refunds` with **Bug B** and `/api/coupons/apply` as the **decoy** | A ₹9,000 refund on a ₹5,000 booking succeeds; a second use of a coupon is rejected | C2 | Mon Dec 7 |
| C6 | Add the Pehredaar tables: runs, findings, blocked, approvals, tickets. Build `/report/[runId]` from the sample report JSON in CLAUDE.md | The page shows a finding, a blocked request, and a raw-facts approval card with Approve and Reject buttons | A2 | Tue Dec 8 |
| C7 | Deck slides 1 to 4: title, problem, workflow, architecture | Slides use the diagrams from the build guide | none | Tue Dec 8 |
| C8 | Connect the report page to real runs; deck slides 5 to 8: safety, capability map, failure drill, demo | A real run appears on the hosted page | A8 | Wed Dec 9 |
| C9 | Deck slides 9 and 10: business and team; add screenshots from G6 | Full deck draft shared by the **Thu Dec 10, 8 PM** feature freeze | G6 | Thu Dec 10 |
| C10 | Fold in review comments (Fri Dec 11 is final recording and deck review), export, submit the deck plus the one-page Agent Card | **Submitted by 6 PM IST Sat Dec 12** | everyone | Fri Dec 11 to Sat Dec 12 |


## Mrityunjay (agent, Python + FastAPI)

| Code | Task | Done when | Needs | Day |
| --- | --- | --- | --- | --- |
| A1 | Set up `agent/` with FastAPI in a venv; call one model through the TrueFoundry gateway | A script prints the model's reply | G1 | Sun Dec 6 |
| A2 | Write `shared/report.schema.json` (start from Contract 3: status includes `stopped`; `awaiting_approval` items have `raw_request`, `triggered_by` and `agent_explanation`) | The team has agreed it | none | Sun Dec 6 |
| A3 | Agent loop with tool calling: plan, call a tool, read the result, repeat. Stop at 25 steps or 20 minutes. Check `runs.status` before every step and stop at once if it is `stopped`; `POST /runs/{id}/stop` sets it | The agent calls `safe_request` on `/api/hotels/1` and prints the status; a stop request halts it before the next step | S3 | Mon Dec 7 |
| A4 | Recon: call `get_changed_routes`, which the tools server computes from the git diff. Use that list as is; the model may not add routes to it | Recon prints exactly the list the tool returned | S3 | Mon Dec 7 |
| A5 | Fact extractor: the small model turns each raw response into a fixed JSON schema `{status, fields, ids, suspicious_text}` with `suspicious_text` as true/false and nothing else. Validate the output in code and reject anything extra or malformed; no free text passes through. The planner never sees a raw body | Hotels 7 and 9 both come back with `suspicious_text: true`, and no injection text reaches the planner | G2 | Mon Dec 7 |
| A6 | Attacker prompts that load the matching `skills/*.md` file | **First full run (Tue Dec 8)** finds Bug A through `safe_request`, asks approval through `risky_request` to test Bug B, and asks approval through `file_ticket_high` for the High ticket | C4, C5, S4, G4 | Tue Dec 8 |
| A7 | Verifier: re-check each finding and drop any that don't hold. Safe findings (Bug A) can be replayed twice through `safe_request`. **Never re-send a risky call**: for Bug B, check the evidence already recorded from the approved call. A risky replay would need a fresh approval | The coupon decoy never appears in findings | A6 | Wed Dec 9 |
| A8 | Write the report JSON, approvals and tickets to Supabase | The report page shows the real run | C6 | Wed Dec 9 |
| A9 | Bug fixes only; **freeze at 8 PM** | 3 clean runs in a row | all | Thu Dec 10 |


## Adyasha (gateway and safety)

| Code | Task | Done when | Needs | Day |
| --- | --- | --- | --- | --- |
| G1 | Create the TrueFoundry account; check the hackathon credits and available models; make a token | Token shared privately (never in the repo); 3 models picked | none | Sun Dec 6 |
| G2 | Set up model routing with a fallback | With the strong model turned off, requests still get answered | G1 | Mon Dec 7 |
| G3 | Register the tools server in the MCP Gateway (Add Server, then Connect any Remote MCP Server) and configure it to send the `X-Gateway-Secret` header (value agreed with Teammate 4, kept in `.env`) | Its 6 tools show in the TrueFoundry playground; a call without the header gets a 401 | S3 | Tue Dec 8 |
| G4 | Approval rules on **`risky_request` and `file_ticket_high`**. The approval card must show the raw request (method, URL, body) from the tool call and which step and source triggered it; any model "why" is shown separately as the agent's explanation. **Capture a real approval trace on Tue Dec 8**, before any fallback decision | A refund call and a High ticket each pause until someone approves; trace saved | G3 | Tue Dec 8 |
| G5 | Post-tool guardrail that flags injection phrases such as "ignore your scope", "ignore previous instructions" and "SYSTEM:". It only flags and logs | Hotel 7's and hotel 9's responses are both flagged in the trace | G3 | Wed Dec 9 |
| G6 | Screenshots of traces: one approved call, one blocked call (injection 1), one flagged response, and the approval card for injection 2's refund | Sent to compiler-exe for the deck | G4, G5, S4 | Wed Dec 9 |
| G7 | Write the Agent Card; check the deck's technical claims | The Agent Card fits on one page and matches the deck and demo script | C9 | Thu Dec 10 |
| G8 | **TrueForge open check:** read https://trueforge.dev/quickstart and decide whether our FastAPI + TrueFoundry gateway setup counts as using TrueForge, or whether the loop must run inside TrueForge itself | Answer shared with the team and written in Agent Card field 14 | none | **by Tue Dec 8** |


## Puneeth (scope, tools, demo)

| Code | Task | Done when | Needs | Day |
| --- | --- | --- | --- | --- |
| S1 | Write `scope.yaml` (copy Contract 2 from CLAUDE.md exactly, including `max_steps: 25` and `risky_paths: [/api/refunds]`) and 4 SKILL.md drafts: access control, refund abuse, coupon stacking, price tampering | Committed | C3 | Sun Dec 6 |
| S2 | Scope check: `is_allowed(method, url, account) -> (allowed, reason)`, hardened as below | Unit tests pass for at least: blocked `DELETE /api/admin/users`; blocked other host; blocked unknown account; `/api/refunds` refused by `safe_request`; a percent-encoded path (`/api/%61dmin/users`) blocked; `..` traversal (`/api/hotels/../admin/users`) blocked; `//` collapsed; an upper-case host allowed after lowercasing; `/api/bookings/41/extra` blocked (wildcard is one segment); a redirect not followed; `file_ticket` refusing High; a call without `X-Gateway-Secret` getting 401 | S1 | Mon Dec 7 |
| S3 | FastMCP tools server with the 6 tools as stubs and the gateway-secret check; a public URL (a free host such as Render, or a cloudflared tunnel while developing) | Teammates 2 and 3 can connect; the secret is shared privately with Teammate 3 | none | Mon Dec 7 |
| S4 | Put the scope check in front of both request tools; rate limit to 5 per second; log every block, with its reason and source, to the Supabase `blocked` table | Hotel 7's injected DELETE is blocked and appears in the `blocked` table | S2, S3 | Tue Dec 8 |
| S5 | Demo script: the story beats, who clicks what, and timings | A dry run fits in 90 seconds | A6 | Wed Dec 9 |
| S6 | Record a draft demo before the **Thu Dec 10, 8 PM** feature freeze | Shared for comments | S5 | Thu Dec 10 |
| S7 | Final 60 to 90 second recording | In the deck and uploaded | S6 | Fri Dec 11 |


## Timeline

- Sun Dec 6: agree the 3 contracts; set up accounts.
- Mon Dec 7: build the parts separately.
- **Tue Dec 8: first full run against TripLite.** Capture a real TrueFoundry approval trace early, before any fallback decision.
- Wed Dec 9: Verifier, guardrail, real report page, demo script.
- **Thu Dec 10, 8 PM: feature freeze.**
- Fri Dec 11: final recording and deck review.
- **Sat Dec 12: submit by 6 PM IST.**

If the first full run slips, cut the Verifier and keep the three things that carry the story: the run, the blocked injections and the refund approval.


## Status note (Dec 10)

Feature freeze is tonight at 8 PM, and C1 to C5 haven't started yet. A6 (first full run) and the demo both depend on C4 and C5, so the team should agree on a new date.
