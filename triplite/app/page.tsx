import Link from "next/link";

export default function Home() {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-4 px-6 py-24 text-center">
      <h1 className="text-[34px] leading-tight font-bold tracking-tight">TripLite</h1>
      <p className="max-w-md text-[17px] text-muted-foreground">
        A demo travel app used as a test target for the Pehredaar security agent. All data is
        synthetic.
      </p>
      <Link
        href="/report/run_001"
        className="mt-4 inline-flex min-h-11 items-center justify-center rounded-xl bg-primary px-6 text-[17px] font-semibold text-primary-foreground transition-colors duration-150 hover:bg-[color-mix(in_srgb,var(--primary),black_12%)] focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background focus-visible:outline-none"
      >
        View sample report
      </Link>
    </main>
  );
}
