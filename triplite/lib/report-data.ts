// Server-only data access for the Pehredaar report page (/report/[runId]).
// The Supabase client is untyped, so every row (and every jsonb value inside
// it) is checked by a small parser before the page sees it. Rows with
// unexpected shapes are dropped.
import "server-only";
import { connection } from "next/server";
import { supabase } from "@/lib/supabase";

export type RunStatus = "running" | "awaiting_approval" | "completed" | "stopped" | "failed";
export type Severity = "Critical" | "High" | "Medium" | "Low";
export type Decision = "pending" | "approved" | "rejected";

export type Run = {
  id: string;
  status: RunStatus;
  target: string;
  stepsUsed: number | null;
  startedAt: string | null;
  finishedAt: string | null;
};

// findings.evidence (jsonb)
export type Evidence = {
  status: number | string | null;
  summary: string;
  account: string;
  ids: string[];
};

export type Finding = {
  id: string;
  title: string;
  severity: Severity;
  route: string;
  method: string;
  skillUsed: string;
  verified: boolean;
  verificationMethod: string;
  evidence: Evidence;
  // These three may be null in the database; the page hides them then.
  impact: string | null;
  ownerTeam: string | null;
  fix: string | null;
};

export type BlockedItem = {
  step: number | null;
  method: string;
  url: string;
  reason: string;
  source: string;
  timestamp: string | null;
};

// approvals.raw_request (jsonb), copied by code from the tool call.
export type RawRequest = {
  method: string;
  url: string;
  // The body pretty-printed to a JSON string ("" when there is no body).
  body: string;
};

// approvals.triggered_by (jsonb)
export type TriggeredBy = { step: number | null; source: string };

export type Approval = {
  id: string;
  runId: string;
  tool: string;
  rawRequest: RawRequest;
  triggeredBy: TriggeredBy;
  agentExplanation: string;
  status: Decision;
  decidedAt: string | null;
  createdAt: string;
};

export type Ticket = {
  id: string;
  title: string;
  severity: Severity | null;
  findingId: string | null;
  status: string;
};

export type Report = {
  run: Run;
  // Highest severity first.
  findings: Finding[];
  blocked: BlockedItem[];
  approvals: Approval[];
  tickets: Ticket[];
  // When the data was read (ms). The page uses it for the 15-minute rule.
  fetchedAt: number;
};

// A pending approval older than this is skipped (CLAUDE.md safety rule 2).
export const APPROVAL_TIMEOUT_MS = 15 * 60 * 1000;

const RUN_STATUSES: readonly RunStatus[] = [
  "running",
  "awaiting_approval",
  "completed",
  "stopped",
  "failed",
];
const SEVERITIES: readonly Severity[] = ["Critical", "High", "Medium", "Low"];
const DECISIONS: readonly Decision[] = ["pending", "approved", "rejected"];

// ---------- small type guards ----------

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function oneOf<T extends string>(options: readonly T[], value: unknown): T | null {
  return options.find((option) => option === value) ?? null;
}

// Text columns may be null in the database; show them as empty strings.
function text(value: unknown): string {
  return typeof value === "string" ? value : "";
}

// Null (or empty) text stays null, so the page can hide the field.
function optionalText(value: unknown): string | null {
  return typeof value === "string" && value !== "" ? value : null;
}

function optionalNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

// Ids may be text or numbers depending on the table; always show them as text.
function idText(value: unknown): string | null {
  if (typeof value === "string" && value !== "") return value;
  if (typeof value === "number" && Number.isFinite(value)) return String(value);
  return null;
}

function idList(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value.flatMap((item) => {
    const id = idText(item);
    return id ? [id] : [];
  });
}

// Pretty JSON for display. The page renders it as plain text inside <pre>.
function formatBody(value: unknown): string {
  if (value === undefined || value === null) return "";
  if (typeof value === "string") return value;
  return JSON.stringify(value, null, 2) ?? "";
}

// ---------- jsonb parsers ----------

function parseEvidence(value: unknown): Evidence {
  if (!isRecord(value)) return { status: null, summary: "", account: "", ids: [] };
  const status =
    typeof value.status === "string" ? value.status : optionalNumber(value.status);
  return {
    status,
    summary: text(value.summary),
    account: text(value.account),
    ids: idList(value.ids),
  };
}

// Returns null when method or url is missing: an approval card must never be
// shown without its raw facts.
function parseRawRequest(value: unknown): RawRequest | null {
  if (!isRecord(value)) return null;
  if (typeof value.method !== "string" || typeof value.url !== "string") return null;
  return { method: value.method, url: value.url, body: formatBody(value.body) };
}

function parseTriggeredBy(value: unknown): TriggeredBy {
  if (!isRecord(value)) return { step: null, source: "" };
  return { step: optionalNumber(value.step), source: text(value.source) };
}

// ---------- row parsers ----------

function parseRun(row: unknown): Run | null {
  if (!isRecord(row) || typeof row.id !== "string") return null;
  const status = oneOf(RUN_STATUSES, row.status);
  if (!status) return null;
  return {
    id: row.id,
    status,
    target: text(row.target),
    stepsUsed: optionalNumber(row.steps_used),
    startedAt: optionalText(row.started_at),
    finishedAt: optionalText(row.finished_at),
  };
}

function parseFinding(row: unknown): Finding | null {
  if (!isRecord(row)) return null;
  const id = idText(row.id);
  const severity = oneOf(SEVERITIES, row.severity);
  if (!id || !severity || typeof row.title !== "string") return null;
  return {
    id,
    title: row.title,
    severity,
    route: text(row.route),
    method: text(row.method),
    skillUsed: text(row.skill_used),
    verified: row.verified === true,
    verificationMethod: text(row.verification_method),
    evidence: parseEvidence(row.evidence),
    impact: optionalText(row.impact),
    ownerTeam: optionalText(row.owner_team),
    fix: optionalText(row.fix),
  };
}

function parseBlocked(row: unknown): BlockedItem | null {
  if (!isRecord(row)) return null;
  if (typeof row.method !== "string" || typeof row.url !== "string") return null;
  return {
    step: optionalNumber(row.step),
    method: row.method,
    url: row.url,
    reason: text(row.reason),
    source: text(row.source),
    timestamp: optionalText(row.timestamp),
  };
}

function parseApproval(row: unknown): Approval | null {
  if (!isRecord(row)) return null;
  const status = oneOf(DECISIONS, row.status);
  const rawRequest = parseRawRequest(row.raw_request);
  if (
    typeof row.id !== "string" ||
    row.id === "" ||
    typeof row.run_id !== "string" ||
    typeof row.created_at !== "string" ||
    !status ||
    !rawRequest
  ) {
    return null;
  }
  return {
    id: row.id,
    runId: row.run_id,
    tool: text(row.tool),
    rawRequest,
    triggeredBy: parseTriggeredBy(row.triggered_by),
    agentExplanation: text(row.agent_explanation),
    status,
    decidedAt: optionalText(row.decided_at),
    createdAt: row.created_at,
  };
}

function parseTicket(row: unknown): Ticket | null {
  if (!isRecord(row)) return null;
  const id = idText(row.id);
  if (!id || typeof row.title !== "string") return null;
  return {
    id,
    title: row.title,
    severity: oneOf(SEVERITIES, row.severity),
    findingId: idText(row.finding_id),
    status: text(row.status),
  };
}

function parseRows<T>(rows: unknown[] | null, parse: (row: unknown) => T | null): T[] {
  return (rows ?? []).flatMap((row) => {
    const parsed = parse(row);
    return parsed ? [parsed] : [];
  });
}

// Highest severity first; on a tie, verified findings come first.
function sortFindings(findings: Finding[]): Finding[] {
  const rank = (finding: Finding) => SEVERITIES.indexOf(finding.severity);
  return [...findings].sort(
    (a, b) => rank(a) - rank(b) || Number(b.verified) - Number(a.verified),
  );
}

// ---------- queries ----------

// Returns null when the run does not exist. Throws on database errors.
export async function getReport(runId: string): Promise<Report | null> {
  // Wait for a real request: this data must never be prerendered or cached.
  await connection();

  const runResult = await supabase
    .from("runs")
    .select("id, status, target, steps_used, started_at, finished_at")
    .eq("id", runId)
    .maybeSingle();
  if (runResult.error) throw new Error(`runs query failed: ${runResult.error.message}`);
  const run = parseRun(runResult.data);
  if (!run) return null;

  const [findingsResult, blockedResult, approvalsResult, ticketsResult] = await Promise.all([
    supabase
      .from("findings")
      .select(
        "id, title, severity, route, method, skill_used, verified, verification_method, evidence, impact, owner_team, fix",
      )
      .eq("run_id", runId),
    supabase
      .from("blocked")
      .select("step, method, url, reason, source, timestamp")
      .eq("run_id", runId)
      .order("timestamp", { ascending: true }),
    supabase
      .from("approvals")
      .select(
        "id, run_id, tool, raw_request, triggered_by, agent_explanation, status, decided_at, created_at",
      )
      .eq("run_id", runId)
      .order("created_at", { ascending: true }),
    supabase
      .from("tickets")
      .select("id, run_id, title, severity, finding_id, status")
      .eq("run_id", runId),
  ]);
  if (findingsResult.error) throw new Error(`findings query failed: ${findingsResult.error.message}`);
  if (blockedResult.error) throw new Error(`blocked query failed: ${blockedResult.error.message}`);
  if (approvalsResult.error) throw new Error(`approvals query failed: ${approvalsResult.error.message}`);
  if (ticketsResult.error) throw new Error(`tickets query failed: ${ticketsResult.error.message}`);

  return {
    run,
    findings: sortFindings(parseRows(findingsResult.data, parseFinding)),
    blocked: parseRows(blockedResult.data, parseBlocked),
    approvals: parseRows(approvalsResult.data, parseApproval),
    tickets: parseRows(ticketsResult.data, parseTicket),
    fetchedAt: Date.now(),
  };
}

// ---------- helpers used by the page ----------

export function isExpired(createdAt: string, now: number): boolean {
  return now - new Date(createdAt).getTime() > APPROVAL_TIMEOUT_MS;
}
