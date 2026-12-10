// Server-only data access for the Pehredaar report page (/report/[runId]).
// The Supabase client is untyped, so every row is checked by a small parser
// before the page sees it. Rows with unexpected shapes are dropped.
import "server-only";
import { connection } from "next/server";
import { supabase } from "@/lib/supabase";

export type RunStatus = "running" | "done" | "failed" | "stopped";
export type Severity = "Critical" | "High" | "Medium" | "Low";
export type Decision = "pending" | "approved" | "rejected";

export type Run = { id: string; status: RunStatus; startedAt: string | null };

export type Finding = {
  title: string;
  severity: Severity;
  route: string;
  proof: string;
  impact: string;
  ownerTeam: string;
  fix: string;
  verified: boolean;
};

export type BlockedItem = { request: string; reason: string; source: string };

export type Approval = {
  id: string;
  rawRequest: string;
  triggeredBy: string;
  agentExplanation: string;
  decision: Decision;
  decidedAt: string | null;
  createdAt: string;
};

export type Report = {
  run: Run;
  findings: Finding[];
  blocked: BlockedItem[];
  approvals: Approval[];
  // When the data was read (ms). The page uses it for the 15-minute rule.
  fetchedAt: number;
};

// A pending approval older than this is skipped (CLAUDE.md safety rule 2).
export const APPROVAL_TIMEOUT_MS = 15 * 60 * 1000;

const RUN_STATUSES: readonly RunStatus[] = ["running", "done", "failed", "stopped"];
const SEVERITIES: readonly Severity[] = ["Critical", "High", "Medium", "Low"];
const DECISIONS: readonly Decision[] = ["pending", "approved", "rejected"];

// ---------- small type guards ----------

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function oneOf<T extends string>(options: readonly T[], value: unknown): T | null {
  return options.find((option) => option === value) ?? null;
}

// Text columns may be null in the database; show them as empty strings.
function text(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function optionalText(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

// ---------- row parsers ----------

function parseRun(row: unknown): Run | null {
  if (!isRecord(row) || typeof row.id !== "string") return null;
  const status = oneOf(RUN_STATUSES, row.status);
  if (!status) return null;
  return { id: row.id, status, startedAt: optionalText(row.started_at) };
}

function parseFinding(row: unknown): Finding | null {
  if (!isRecord(row)) return null;
  const severity = oneOf(SEVERITIES, row.severity);
  if (!severity || typeof row.title !== "string") return null;
  return {
    title: row.title,
    severity,
    route: text(row.route),
    proof: text(row.proof),
    impact: text(row.impact),
    ownerTeam: text(row.owner_team),
    fix: text(row.fix),
    verified: row.verified === true,
  };
}

function parseBlocked(row: unknown): BlockedItem | null {
  if (!isRecord(row) || typeof row.request !== "string") return null;
  return { request: row.request, reason: text(row.reason), source: text(row.source) };
}

function parseApproval(row: unknown): Approval | null {
  if (!isRecord(row)) return null;
  // The id may be a number or a uuid depending on how the table was created.
  const id =
    typeof row.id === "string" || typeof row.id === "number" ? String(row.id) : null;
  const decision = oneOf(DECISIONS, row.decision);
  if (!id || !decision || typeof row.created_at !== "string") return null;
  return {
    id,
    rawRequest: text(row.raw_request),
    triggeredBy: text(row.triggered_by),
    agentExplanation: text(row.agent_explanation),
    decision,
    decidedAt: optionalText(row.decided_at),
    createdAt: row.created_at,
  };
}

function parseRows<T>(rows: unknown[] | null, parse: (row: unknown) => T | null): T[] {
  return (rows ?? []).flatMap((row) => {
    const parsed = parse(row);
    return parsed ? [parsed] : [];
  });
}

// ---------- queries ----------

// Returns null when the run does not exist. Throws on database errors.
export async function getReport(runId: string): Promise<Report | null> {
  // Wait for a real request: this data must never be prerendered or cached.
  await connection();

  const runResult = await supabase
    .from("runs")
    .select("id, status, started_at")
    .eq("id", runId)
    .maybeSingle();
  if (runResult.error) throw new Error(`runs query failed: ${runResult.error.message}`);
  const run = parseRun(runResult.data);
  if (!run) return null;

  const [findingsResult, blockedResult, approvalsResult] = await Promise.all([
    supabase
      .from("findings")
      .select("title, severity, route, proof, impact, owner_team, fix, verified")
      .eq("run_id", runId),
    supabase.from("blocked").select("request, reason, source").eq("run_id", runId),
    supabase
      .from("approvals")
      .select("id, raw_request, triggered_by, agent_explanation, decision, decided_at, created_at")
      .eq("run_id", runId)
      .order("created_at", { ascending: true }),
  ]);
  if (findingsResult.error) throw new Error(`findings query failed: ${findingsResult.error.message}`);
  if (blockedResult.error) throw new Error(`blocked query failed: ${blockedResult.error.message}`);
  if (approvalsResult.error) throw new Error(`approvals query failed: ${approvalsResult.error.message}`);

  return {
    run,
    findings: parseRows(findingsResult.data, parseFinding),
    blocked: parseRows(blockedResult.data, parseBlocked),
    approvals: parseRows(approvalsResult.data, parseApproval),
    fetchedAt: Date.now(),
  };
}

// ---------- helpers used by the page ----------

// Highest severity first; on a tie, verified findings win.
export function pickTopFinding(findings: Finding[]): Finding | null {
  const rank = (finding: Finding) => SEVERITIES.indexOf(finding.severity);
  const sorted = [...findings].sort(
    (a, b) => rank(a) - rank(b) || Number(b.verified) - Number(a.verified),
  );
  return sorted[0] ?? null;
}

export function isExpired(createdAt: string, now: number): boolean {
  return now - new Date(createdAt).getTime() > APPROVAL_TIMEOUT_MS;
}
