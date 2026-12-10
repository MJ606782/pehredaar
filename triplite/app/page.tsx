// TripLite home page: header, hero, hotel tickets and footer.
// Hotels are read on the server. Only id, name, city and price are selected;
// the description column is never read here (it holds planted test content).
import { Suspense } from "react";
import Link from "next/link";
import { connection } from "next/server";
import { ThemeToggle } from "@/components/theme-toggle";

type Hotel = {
  id: number | string;
  name: string;
  city: string;
  price_per_night: number | string | null;
};

// Indian digit grouping: 4500 -> "4,500", 125000 -> "1,25,000".
const priceFormat = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });

// "₹4,500", or null when the price is missing or not a number.
function formatPrice(value: Hotel["price_per_night"]): string | null {
  const amount = typeof value === "string" ? Number(value) : value;
  if (amount === null || !Number.isFinite(amount)) return null;
  return `₹${priceFormat.format(amount)}`;
}

// A ticket is one card split into a body and a 140px stub.
const TICKET_CLASS =
  "relative grid min-h-24 grid-cols-[1fr_140px] rounded-[12px] border border-border bg-card";

// The stub's left edge is a dashed hairline. Two pseudo-element circles in the
// page colour sit on that line at the top and bottom edges, so the card looks
// notched. Each circle shows only half of its hairline outline (the half
// inside the card): two sides are transparent, then the circle is rotated.
const STUB_CLASS = [
  "relative flex flex-col justify-center rounded-r-[11px] border-l border-dashed border-border px-4 py-3",
  "before:absolute before:-top-[8.5px] before:-left-[8.5px] before:size-4 before:rounded-full before:border before:border-border before:border-t-transparent before:border-r-transparent before:bg-background before:-rotate-45 before:content-['']",
  "after:absolute after:-bottom-[8.5px] after:-left-[8.5px] after:size-4 after:rounded-full after:border after:border-border after:border-t-transparent after:border-r-transparent after:bg-background after:rotate-135 after:content-['']",
].join(" ");

export default function Home() {
  return (
    <div className="flex flex-1 flex-col">
      <header className="border-b border-border">
        <div className="mx-auto flex w-full max-w-5xl items-center justify-between gap-4 px-5 py-2 sm:px-6">
          <span className="font-display text-[22px] font-bold tracking-[-0.02em]">TripLite</span>
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <Link
              href="/report/run_001"
              className="inline-flex min-h-11 items-center rounded-md px-1 text-[15px] font-medium text-link underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background focus-visible:outline-none"
            >
              Security report
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-10 px-5 pt-12 pb-16 sm:px-6">
        <div className="flex max-w-[65ch] flex-col gap-3">
          <h1 className="font-display text-[34px] leading-[1.05] font-bold tracking-[-0.02em] sm:text-[44px]">
            Stays across India
          </h1>
          <p className="text-[17px] text-muted-foreground">
            Hotels priced per night. Booking is not live in this demo.
          </p>
        </div>

        <Suspense fallback={<TicketSkeleton />}>
          <HotelTickets />
        </Suspense>
      </main>

      <footer className="border-t border-border">
        <p className="mx-auto w-full max-w-5xl px-5 py-6 text-[13px] text-muted-foreground sm:px-6">
          TripLite is a demo app used as a test target for the Pehredaar security agent. All
          data is synthetic.
        </p>
      </footer>
    </div>
  );
}

// Reads hotels at request time. Never throws: any failure shows a quiet card.
async function HotelTickets() {
  await connection();

  let hotels: Hotel[];
  try {
    // Imported here, not at the top of the file: lib/supabase.ts throws on
    // import when its environment variables are missing, and that must not
    // crash the home page.
    const { supabase } = await import("@/lib/supabase");
    const { data, error } = await supabase
      .from("hotels")
      .select("id, name, city, price_per_night")
      .order("id");
    if (error) throw error;
    hotels = (data ?? []) as Hotel[];
  } catch (error) {
    console.error("Home page: could not load hotels", error);
    return <QuietCard>Hotels are unavailable right now.</QuietCard>;
  }

  if (hotels.length === 0) return <QuietCard>No hotels listed yet.</QuietCard>;

  return (
    <ul className="grid grid-cols-1 gap-4 md:grid-cols-2">
      {hotels.map((hotel) => {
        const price = formatPrice(hotel.price_per_night);
        return (
          <li key={hotel.id}>
            <article className={TICKET_CLASS}>
              <div className="flex min-w-0 flex-col justify-center gap-0.5 px-5 py-4">
                <h2 className="font-display text-[20px] leading-tight font-semibold tracking-[-0.02em]">
                  {hotel.name}
                </h2>
                <p className="text-[15px] text-muted-foreground">{hotel.city}</p>
              </div>
              {/* Teal stub. The dashed divider is a light line here so it stays
                  visible against the teal (the skeleton keeps the grey one). */}
              <div className={`${STUB_CLASS} border-l-white/60 bg-primary text-primary-foreground`}>
                {price !== null ? (
                  <>
                    <span className="font-display text-[22px] leading-tight font-bold tracking-[-0.02em]">
                      {price}
                    </span>
                    <span className="text-[13px]">per night</span>
                  </>
                ) : (
                  <span className="text-[15px] font-medium">Price on request</span>
                )}
              </div>
            </article>
          </li>
        );
      })}
    </ul>
  );
}

// Same shape as a ticket, in grey. The pulse stops under reduced motion.
function TicketSkeleton() {
  const block = "animate-pulse rounded-md bg-muted motion-reduce:animate-none";
  return (
    <ul aria-label="Loading hotels" className="grid grid-cols-1 gap-4 md:grid-cols-2">
      {Array.from({ length: 4 }, (_, index) => (
        <li key={index} className={TICKET_CLASS}>
          <div className="flex flex-col justify-center gap-2 px-5 py-4">
            <div className={`${block} h-5 w-3/4`} />
            <div className={`${block} h-4 w-1/3`} />
          </div>
          <div className={`${STUB_CLASS} gap-2 bg-muted`}>
            <div className="h-5 w-2/3 rounded-md bg-border" />
            <div className="h-3 w-1/2 rounded-md bg-border" />
          </div>
        </li>
      ))}
    </ul>
  );
}

function QuietCard({ children }: { children: React.ReactNode }) {
  return (
    <p className="max-w-xl rounded-[12px] border border-border bg-card px-5 py-4 text-[15px] text-muted-foreground">
      {children}
    </p>
  );
}
