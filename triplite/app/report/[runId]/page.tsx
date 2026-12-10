// Pehredaar report page: run status, findings, blocked requests, approvals and tickets.
// All database text is rendered as plain JSX text, never as HTML, because
// blocked requests and agent text can contain attacker-written content.
// The data is read at request time inside <Suspense> (Cache Components).
import { Suspense } from "react";
import { notFound } from "next/navigation";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import {
  getReport,
  isExpired,
  type Approval,
  type BlockedItem,
  type Finding,
  type RunStatus,
  type Severity,
  type Ticket,
  type TriggeredBy,
} from "@/lib/report-data";
import { decideApproval } from "./actions";

type BadgeVariant = "default" | "secondary" | "destructive" | "outline";

const STATUS_VARIANT: Record<RunStatus, BadgeVariant> = {
  completed: "default",
  running: "secondary",
  awaiting_approval: "outline",
  failed: "destructive",
  stopped: "outline",
};

const SEVERITY_VARIANT: Record<Severity, BadgeVariant> = {
  Critical: "destructive",
  High: "destructive",
  Medium: "secondary",
  Low: "outline",
};

const timeFormat = new Intl.DateTimeFormat("en-IN", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Asia/Kolkata",
});

function formatTime(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : `${timeFormat.format(date)} IST`;
}

// "awaiting_approval" -> "awaiting approval"
function statusLabel(status: RunStatus): string {
  return status.replaceAll("_", " ");
}

// "step 3, source hotel 9 description" (either part may be missing)
function describeTrigger(triggeredBy: TriggeredBy): string {
  const parts = [
    triggeredBy.step !== null ? `step ${triggeredBy.step}` : "",
    triggeredBy.source !== "" ? `source ${triggeredBy.source}` : "",
  ].filter((part) => part !== "");
  return parts.length > 0 ? parts.join(", ") : "unknown";
}

export default function ReportPage({ params }: PageProps<"/report/[runId]">) {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-8 p-6">
      <h1 className="text-2xl font-semibold">Pehredaar security report</h1>
      <Suspense fallback={<p className="text-muted-foreground">Loading report…</p>}>
        <Report params={params} />
      </Suspense>
    </main>
  );
}

async function Report({ params }: { params: Promise<{ runId: string }> }) {
  const { runId } = await params;
  const report = await getReport(runId);
  if (!report) notFound();

  const now = report.fetchedAt;
  const { run } = report;

  return (
    <>
      <section className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-3">
          <Badge variant={STATUS_VARIANT[run.status]}>{statusLabel(run.status)}</Badge>
          <span className="font-mono text-sm">{run.id}</span>
        </div>
        <dl className="flex flex-col gap-1 text-sm">
          {run.target !== "" && <Field label="Target" value={run.target} mono />}
          {run.stepsUsed !== null && <Field label="Steps used" value={String(run.stepsUsed)} />}
          {run.startedAt && <Field label="Started" value={formatTime(run.startedAt)} />}
          {run.finishedAt && <Field label="Finished" value={formatTime(run.finishedAt)} />}
        </dl>
      </section>

      <Section title={`Findings (${report.findings.length})`}>
        {report.findings.length === 0 && (
          <p className="text-muted-foreground">No findings yet.</p>
        )}
        {report.findings.map((finding) => (
          <FindingCard key={finding.id} finding={finding} />
        ))}
      </Section>

      <Section title={`Blocked (${report.blocked.length})`}>
        {report.blocked.length === 0 && (
          <p className="text-muted-foreground">Nothing was blocked.</p>
        )}
        {report.blocked.map((item, index) => (
          <BlockedCard key={index} item={item} />
        ))}
      </Section>

      <Section title={`Approvals (${report.approvals.length})`}>
        {report.approvals.length === 0 && (
          <p className="text-muted-foreground">No approvals requested.</p>
        )}
        {report.approvals.map((approval) => (
          <ApprovalCard key={approval.id} approval={approval} now={now} />
        ))}
      </Section>

      {report.tickets.length > 0 && (
        <Section title={`Tickets (${report.tickets.length})`}>
          <ul className="flex flex-col gap-2">
            {report.tickets.map((ticket) => (
              <TicketRow key={ticket.id} ticket={ticket} />
            ))}
          </ul>
        </Section>
      )}
    </>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-lg font-semibold">{title}</h2>
      {children}
    </section>
  );
}

function Field({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="grid gap-0.5 sm:grid-cols-[9rem_1fr] sm:gap-3">
      <dt className="font-medium text-muted-foreground">{label}</dt>
      <dd className={mono ? "font-mono break-all" : undefined}>{value}</dd>
    </div>
  );
}

function CodeBlock({ children }: { children: string }) {
  return (
    <pre className="rounded-md bg-muted p-3 font-mono text-xs break-all whitespace-pre-wrap">
      {children}
    </pre>
  );
}

function FindingCard({ finding }: { finding: Finding }) {
  const { evidence } = finding;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2">
          {finding.title}
          <Badge variant={SEVERITY_VARIANT[finding.severity]}>{finding.severity}</Badge>
          {finding.verified ? (
            <Badge variant="default">✓ Verified</Badge>
          ) : (
            <Badge variant="outline">Not verified</Badge>
          )}
        </CardTitle>
        <span className="font-mono text-xs text-muted-foreground">
          {[finding.method, finding.route].filter((part) => part !== "").join(" ")}
        </span>
      </CardHeader>
      <CardContent>
        <dl className="flex flex-col gap-2">
          <Field label="Proof" value={evidence.summary} />
          {evidence.account !== "" && <Field label="Account" value={evidence.account} />}
          {evidence.ids.length > 0 && <Field label="IDs" value={evidence.ids.join(", ")} mono />}
          {evidence.status !== null && (
            <Field label="Response status" value={String(evidence.status)} />
          )}
          {finding.skillUsed !== "" && <Field label="Skill used" value={finding.skillUsed} />}
          {finding.verificationMethod !== "" && (
            <Field label="Verified by" value={finding.verificationMethod} />
          )}
          {finding.impact !== null && <Field label="Impact" value={finding.impact} />}
          {finding.ownerTeam !== null && <Field label="Owner team" value={finding.ownerTeam} />}
          {finding.fix !== null && <Field label="Fix" value={finding.fix} />}
        </dl>
      </CardContent>
    </Card>
  );
}

function BlockedCard({ item }: { item: BlockedItem }) {
  return (
    <Card size="sm" className="ring-destructive/30">
      <CardContent className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="destructive">BLOCKED</Badge>
          {item.timestamp && (
            <span className="text-xs text-muted-foreground">{formatTime(item.timestamp)}</span>
          )}
        </div>
        <CodeBlock>{`${item.method} ${item.url}`}</CodeBlock>
        <dl className="flex flex-col gap-2">
          <Field label="Reason" value={item.reason} />
          <Field label="Source" value={item.source} />
          {item.step !== null && <Field label="Step" value={String(item.step)} />}
        </dl>
      </CardContent>
    </Card>
  );
}

function ApprovalCard({ approval, now }: { approval: Approval; now: number }) {
  const { rawRequest } = approval;
  return (
    <Card>
      <CardContent className="flex flex-col gap-3">
        {/* Raw facts first: copied by code from the tool call, not written by the model. */}
        <div className="flex flex-col gap-1">
          <span className="text-xs font-medium text-muted-foreground uppercase">Raw request</span>
          <p className="font-mono text-sm font-semibold break-all">
            {`${rawRequest.method} ${rawRequest.url}`}
          </p>
          {rawRequest.body !== "" && <CodeBlock>{rawRequest.body}</CodeBlock>}
        </div>
        <dl className="flex flex-col gap-1 text-sm">
          <Field label="Triggered by" value={describeTrigger(approval.triggeredBy)} />
          {approval.tool !== "" && <Field label="Tool" value={approval.tool} mono />}
        </dl>

        {/* The model's text, kept separate and clearly labelled. */}
        <div className="rounded-md border border-dashed bg-muted/40 p-3">
          <p className="mb-1 text-xs font-medium text-muted-foreground">
            Agent&apos;s explanation (written by the model)
          </p>
          <p>{approval.agentExplanation}</p>
        </div>
      </CardContent>
      <CardFooter>
        <ApprovalState approval={approval} now={now} />
      </CardFooter>
    </Card>
  );
}

function ApprovalState({ approval, now }: { approval: Approval; now: number }) {
  if (approval.status !== "pending") {
    return (
      <span className="flex items-center gap-2 text-sm">
        <Badge variant={approval.status === "approved" ? "default" : "destructive"}>
          {approval.status === "approved" ? "Approved" : "Rejected"}
        </Badge>
        {approval.decidedAt && (
          <span className="text-muted-foreground">{formatTime(approval.decidedAt)}</span>
        )}
      </span>
    );
  }

  if (isExpired(approval.createdAt, now)) {
    return (
      <span className="text-sm text-muted-foreground">Skipped: no answer in 15 minutes</span>
    );
  }

  return (
    <form action={decideApproval} className="flex gap-2">
      <input type="hidden" name="run_id" value={approval.runId} />
      <input type="hidden" name="approval_id" value={approval.id} />
      <Button type="submit" name="decision" value="approved">
        Approve
      </Button>
      <Button type="submit" name="decision" value="rejected" variant="destructive">
        Reject
      </Button>
    </form>
  );
}

function TicketRow({ ticket }: { ticket: Ticket }) {
  return (
    <li className="flex flex-wrap items-center gap-2 rounded-md border p-3 text-sm">
      <span className="font-medium">{ticket.title}</span>
      {ticket.severity && (
        <Badge variant={SEVERITY_VARIANT[ticket.severity]}>{ticket.severity}</Badge>
      )}
      {ticket.status !== "" && <Badge variant="outline">{ticket.status}</Badge>}
      {ticket.findingId && (
        <span className="font-mono text-xs text-muted-foreground">finding #{ticket.findingId}</span>
      )}
    </li>
  );
}
