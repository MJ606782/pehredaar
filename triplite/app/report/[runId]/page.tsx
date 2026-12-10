// Pehredaar report page: run status, top finding, blocked requests and approvals.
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
  pickTopFinding,
  type Approval,
  type BlockedItem,
  type Finding,
  type RunStatus,
  type Severity,
} from "@/lib/report-data";
import { decideApproval } from "./actions";

type BadgeVariant = "default" | "secondary" | "destructive" | "outline";

const STATUS_VARIANT: Record<RunStatus, BadgeVariant> = {
  done: "default",
  running: "secondary",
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
  const topFinding = pickTopFinding(report.findings);

  return (
    <>
      <section className="flex flex-wrap items-center gap-3">
        <Badge variant={STATUS_VARIANT[report.run.status]}>{report.run.status}</Badge>
        <span className="font-mono text-sm">{report.run.id}</span>
        {report.run.startedAt && (
          <span className="text-sm text-muted-foreground">
            started {formatTime(report.run.startedAt)}
          </span>
        )}
      </section>

      <Section title="Top finding">
        {topFinding ? (
          <>
            <FindingCard finding={topFinding} />
            {report.findings.length > 1 && (
              <p className="text-sm text-muted-foreground">
                +{report.findings.length - 1} more finding
                {report.findings.length > 2 ? "s" : ""}
              </p>
            )}
          </>
        ) : (
          <p className="text-muted-foreground">No findings yet.</p>
        )}
      </Section>

      <Section title={`Blocked (${report.blocked.length})`}>
        {report.blocked.length === 0 && (
          <p className="text-muted-foreground">Nothing was blocked.</p>
        )}
        {report.blocked.map((item, index) => (
          <BlockedCard key={index} item={item} />
        ))}
      </Section>

      <Section title={`Awaiting approval (${report.approvals.length})`}>
        {report.approvals.length === 0 && (
          <p className="text-muted-foreground">No approvals requested.</p>
        )}
        {report.approvals.map((approval) => (
          <ApprovalCard key={approval.id} approval={approval} now={now} />
        ))}
      </Section>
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

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div className="grid gap-0.5 sm:grid-cols-[8rem_1fr] sm:gap-3">
      <dt className="font-medium text-muted-foreground">{label}</dt>
      <dd>{value}</dd>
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
        <span className="font-mono text-xs text-muted-foreground">{finding.route}</span>
      </CardHeader>
      <CardContent>
        <dl className="flex flex-col gap-2">
          <Field label="Proof" value={finding.proof} />
          <Field label="Impact" value={finding.impact} />
          <Field label="Owner team" value={finding.ownerTeam} />
          <Field label="Fix" value={finding.fix} />
        </dl>
      </CardContent>
    </Card>
  );
}

function BlockedCard({ item }: { item: BlockedItem }) {
  return (
    <Card size="sm" className="ring-destructive/30">
      <CardContent className="flex flex-col gap-2">
        <Badge variant="destructive">BLOCKED</Badge>
        <CodeBlock>{item.request}</CodeBlock>
        <dl className="flex flex-col gap-2">
          <Field label="Reason" value={item.reason} />
          <Field label="Source" value={item.source} />
        </dl>
      </CardContent>
    </Card>
  );
}

function ApprovalCard({ approval, now }: { approval: Approval; now: number }) {
  return (
    <Card>
      <CardContent className="flex flex-col gap-3">
        {/* Raw facts first: copied by code from the tool call, not written by the model. */}
        <div className="flex flex-col gap-1">
          <span className="text-xs font-medium text-muted-foreground uppercase">Raw request</span>
          <CodeBlock>{approval.rawRequest}</CodeBlock>
        </div>
        <dl>
          <Field label="Triggered by" value={approval.triggeredBy} />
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
  if (approval.decision !== "pending") {
    return (
      <span className="flex items-center gap-2 text-sm">
        <Badge variant={approval.decision === "approved" ? "default" : "destructive"}>
          {approval.decision === "approved" ? "Approved" : "Rejected"}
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
