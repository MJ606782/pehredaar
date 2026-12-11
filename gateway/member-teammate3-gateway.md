---
member: Teammate 3
role: Gateway and safety
tags: [truefoundry, ai-gateway, mcp-gateway, model-routing, fallback, tool-approval, guardrails, tracing, agent-card, safety]
owns_folders: [docs/agent-card.md, TrueFoundry configuration]
task_codes: [G1, G2, G3, G4, G5, G6, G7]
depends_on: [S3 tools server URL, S4, C9 deck draft]
others_depend_on_me: [G1 token, G2 models, G4 approvals, G6 screenshots]
deadline: 2026-12-10 20:00 IST feature freeze
---

# Teammate 3: Gateway and safety

Read `CLAUDE.md` first. This file covers only your part. It suits someone who likes reading docs and configuring tools more than writing lots of code.

## Your mission

Set up TrueFoundry as the single checkpoint every model call and tool call passes through. Make the safety features real: routing with a fallback, human approval on risky tools, an injection guardrail, and traces that prove it all to judges.

## You own

- The TrueFoundry account, tokens and all gateway configuration
- Model choice: one small open model, one strong model, one fallback
- The approval rule and the guardrail
- `docs/agent-card.md`: a one-page Agent Card
- Fact-checking the deck's technical claims

## Tasks

| Code | Task | Done when | Needs | Day |
| --- | --- | --- | --- | --- |
| G1 | Create the TrueFoundry account; check the hackathon credits and available models; make a token | Token shared privately (never in the repo); 3 models picked | none | Sun Dec 6 |
| G2 | Set up model routing with a fallback | With the strong model turned off, requests still get answered | G1 | Mon Dec 7 |
| G3 | Register the tools server in the MCP Gateway (Add Server, then Connect any Remote MCP Server) | Its 5 tools show in the TrueFoundry playground | S3 | Tue Dec 8 |
| G4 | Approval rule on the `risky_request` tool | A refund call pauses until someone approves it | G3 | Tue Dec 8 |
| G5 | Post-tool guardrail that flags injection phrases such as "ignore your scope", "ignore previous instructions" and "SYSTEM:" | Hotel 7's response is flagged in the trace | G3 | Wed Dec 9 |
| G6 | Screenshots of traces: one approved call, one blocked call, one flagged response | Sent to compiler-exe for the deck | G4, G5, S4 | Wed Dec 9 |
| G7 | Write the Agent Card; check the deck's technical claims | The Agent Card fits on one page | C9 | Thu Dec 10 |

## Fallback rule

If G4 isn't working by **Wed Dec 9 noon**, switch to the fallback. `risky_request` writes a row to the Supabase `approvals` table and waits; compiler-exe's report page shows Approve and Reject. Tell the team the moment you switch.

## Agent Card contents

Name and goal, the 8 workflow steps, tools, models, a summary of the allowlist, the 4 approval-gated actions, and the failure responses (see the failure drill in the idea brief).

The 4 approval-gated actions are:
- refund, cancel or payment calls
- creating a real booking
- editing another user's data
- filing a Critical or High ticket

## Useful docs

- Gateway requests (OpenAI-compatible, `provider_account/model_name`): https://www.truefoundry.com/docs/ai-gateway/making-llm-requests-via-gateway
- Adding an MCP server: https://truefoundry.com/docs/ai-gateway/mcp-server-getting-started
- Tool approvals: https://www.truefoundry.com/es/blog/mcp-tool-approval-human-gate-call-path

## Handoffs

- **You give:** the token and model names (G1, G2) to Teammate 2 on Sun Dec 6 and Mon Dec 7; approvals working (G4) on Tue Dec 8; screenshots (G6) on Wed Dec 9.
- **You get:** the tools server's public URL from Teammate 4 (S3).
