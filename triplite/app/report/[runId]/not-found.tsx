// Shown when /report/[runId] is opened with a run id that doesn't exist.
export default function RunNotFound() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-4 px-5 py-12 sm:px-6">
      <h1 className="font-display text-[34px] leading-[1.05] font-bold tracking-[-0.02em]">
        Run not found
      </h1>
      <p className="max-w-[65ch] rounded-[12px] border border-border bg-card px-5 py-4 text-[17px] text-muted-foreground">
        There is no Pehredaar run with this id. The run may still be starting, or the link may be
        mistyped. Check the run id and reload in a moment.
      </p>
    </main>
  );
}
