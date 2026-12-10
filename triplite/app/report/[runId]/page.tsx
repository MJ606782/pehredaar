// Pehredaar report page: run status, findings, blocked requests, approvals and tickets.
// All database text is rendered as plain JSX text, never as HTML, because
// blocked requests and agent text can contain attacker-written content.
// The data is read at request time inside <Suspense> (Cache Components).
import { Suspense } from "react";
import { notFound } from "next/navigation";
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

// Soft pills: a tinted background with darker text of the same hue. The pill
// always shows the word too, so colour is never the only signal.
type PillTone = "green" | "amber" | "red" | "blue" | "grey";

const PILL_CLASS: Record<PillTone, string> = {
  green: "bg-pill-green-bg text-pill-green",
  amber: "bg-pill-amber-bg text-pill-amber",
  red: "bg-pill-red-bg text-pill-red",
  blue: "bg-pill-blue-bg text-pill-blue",
  grey: "bg-pill-grey-bg text-muted-foreground",
};

const STATUS_TONE: Record<RunStatus, PillTone> = {
  completed: "green",
  running: "blue",
  awaiting_approval: "amber",
  failed: "red",
  stopped: "grey",
};

const SEVERITY_TONE: Record<Severity, PillTone> = {
  Critical: "red",
  High: "red",
  Medium: "amber",
  Low: "grey",
};

// Shared look for cards: white, 14px radius, 1px hairline, no shadow.
const CARD_CLASS = "rounded-[14px] border border-border shadow-none ring-0 py-4 text-[15px]";
const CARD_SIDES = "px-5";

// Both approval buttons: at least 44px tall, visible keyboard focus ring.
const ACTION_BUTTON_CLASS =
  "h-11 min-w-28 rounded-xl px-5 text-[17px] font-normal transition-colors duration-150 focus-visible:border-transparent focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-card";

const timeFormat = new Intl.DateTimeFormat("en-IN", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Asia/Kolkata",
});

function formatTime(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : `${timeFormat.format(date)} IST`;
}

// "awaiting_approval" -> "Awaiting approval"
function statusLabel(status: RunStatus): string {
  const words = status.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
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
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-7 px-5 py-10 sm:px-6">
      <h1 className="text-[34px] leading-tight font-bold tracking-tight">
        Pehredaar security report
      </h1>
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
      <section className="flex flex-col gap-3 rounded-[14px] border border-border bg-card px-5 py-4">
        <div className="flex flex-wrap items-center gap-3">
          <Pill tone={STATUS_TONE[run.status]}>{statusLabel(run.status)}</Pill>
          <span className="font-mono text-[15px]">{run.id}</span>
        </div>
        <dl className="flex flex-col gap-1.5 text-[15px]">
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
          <ul className="flex flex-col overflow-hidden rounded-[14px] border border-border bg-card">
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
    <section className="flex flex-col gap-2">
      {/* Quiet group header, like an iOS grouped list. */}
      <h2 className="px-4 text-[13px] font-normal text-muted-foreground">{title}</h2>
      {children}
    </section>
  );
}

function Field({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="grid gap-0.5 sm:grid-cols-[9rem_1fr] sm:gap-3">
      <dt className="text-[13px] leading-6 text-muted-foreground">{label}</dt>
      <dd className={mono ? "font-mono break-all" : undefined}>{value}</dd>
    </div>
  );
}

function CodeBlock({ children }: { children: string }) {
  return (
    <pre className="rounded-[10px] bg-muted px-3 py-2.5 font-mono text-[13px] break-all whitespace-pre-wrap">
      {children}
    </pre>
  );
}

function Pill({ tone, children }: { tone: PillTone; children: React.ReactNode }) {
  return (
    <span
      className={`inline-flex h-6 items-center rounded-full px-2.5 text-[13px] font-medium whitespace-nowrap ${PILL_CLASS[tone]}`}
    >
      {children}
    </span>
  );
}

function FindingCard({ finding }: { finding: Finding }) {
  const { evidence } = finding;
  return (
    <Card className={CARD_CLASS}>
      <CardHeader className={`${CARD_SIDES} gap-1.5`}>
        <CardTitle className="flex flex-wrap items-center gap-2 text-[17px] font-semibold">
          {finding.title}
          <Pill tone={SEVERITY_TONE[finding.severity]}>{finding.severity}</Pill>
          {finding.verified ? (
            <Pill tone="green">✓ Verified</Pill>
          ) : (
            <Pill tone="grey">Not verified</Pill>
          )}
        </CardTitle>
        <span className="font-mono text-[13px] text-muted-foreground">
          {[finding.method, finding.route].filter((part) => part !== "").join(" ")}
        </span>
      </CardHeader>
      <CardContent className={CARD_SIDES}>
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
    <Card className={CARD_CLASS}>
      <CardContent className={`${CARD_SIDES} flex flex-col gap-3`}>
        <div className="flex flex-wrap items-center gap-2">
          <Pill tone="red">BLOCKED</Pill>
          {item.timestamp && (
            <span className="text-[13px] text-muted-foreground">{formatTime(item.timestamp)}</span>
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
    <Card className={`${CARD_CLASS} pb-0`}>
      <CardContent className={`${CARD_SIDES} flex flex-col gap-4`}>
        {/* Raw facts first: copied by code from the tool call, not written by the model. */}
        <div className="flex flex-col gap-1.5">
          <span className="text-[13px] font-medium text-muted-foreground uppercase">
            Raw request
          </span>
          <p className="rounded-[10px] bg-muted px-3 py-2.5 font-mono text-[15px] font-semibold break-all">
            {`${rawRequest.method} ${rawRequest.url}`}
          </p>
          {rawRequest.body !== "" && <CodeBlock>{rawRequest.body}</CodeBlock>}
        </div>
        <dl className="flex flex-col gap-1.5">
          <Field label="Triggered by" value={describeTrigger(approval.triggeredBy)} />
          {approval.tool !== "" && <Field label="Tool" value={approval.tool} mono />}
        </dl>

        {/* The model's text, kept separate and clearly labelled. */}
        <div className="rounded-[10px] border border-dashed border-border p-3">
          <p className="mb-1 text-[13px] font-medium text-muted-foreground">
            Agent&apos;s explanation (written by the model)
          </p>
          <p>{approval.agentExplanation}</p>
        </div>
      </CardContent>
      <CardFooter className={`${CARD_SIDES} border-border bg-card py-3`}>
        <ApprovalState approval={approval} now={now} />
      </CardFooter>
    </Card>
  );
}

function ApprovalState({ approval, now }: { approval: Approval; now: number }) {
  if (approval.status !== "pending") {
    return (
      <span className="flex items-center gap-2 text-[15px]">
        <Pill tone={approval.status === "approved" ? "green" : "red"}>
          {approval.status === "approved" ? "Approved" : "Rejected"}
        </Pill>
        {approval.decidedAt && (
          <span className="text-muted-foreground">{formatTime(approval.decidedAt)}</span>
        )}
      </span>
    );
  }

  if (isExpired(approval.createdAt, now)) {
    return (
      <span className="flex flex-wrap items-center gap-2 text-[15px] text-muted-foreground">
        <Pill tone="amber">Skipped</Pill>
        Skipped: no answer in 15 minutes
      </span>
    );
  }

  return (
    <form action={decideApproval} className="flex flex-wrap gap-3">
      <input type="hidden" name="run_id" value={approval.runId} />
      <input type="hidden" name="approval_id" value={approval.id} />
      {/* Approve is the only prominent button; Reject is a quiet grey one. */}
      <Button
        type="submit"
        name="decision"
        value="approved"
        className={`${ACTION_BUTTON_CLASS} font-semibold hover:bg-[color-mix(in_srgb,var(--primary),black_12%)]`}
      >
        Approve
      </Button>
      <Button
        type="submit"
        name="decision"
        value="rejected"
        variant="secondary"
        className={ACTION_BUTTON_CLASS}
      >
        Reject
      </Button>
    </form>
  );
}

function TicketRow({ ticket }: { ticket: Ticket }) {
  return (
    <li className="flex min-h-11 flex-wrap items-center gap-2 border-b border-border px-5 py-3 text-[15px] last:border-b-0">
      <span className="font-medium">{ticket.title}</span>
      {ticket.severity && <Pill tone={SEVERITY_TONE[ticket.severity]}>{ticket.severity}</Pill>}
      {ticket.status !== "" && <Pill tone="grey">{ticket.status}</Pill>}
      {ticket.findingId && (
        <span className="font-mono text-[13px] text-muted-foreground">finding #{ticket.findingId}</span>
      )}
    </li>
  );
}
