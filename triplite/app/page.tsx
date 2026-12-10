// TripLite home page: header, hero, hotel grid and footer.
// Hotels are read on the server. Only id, name, city and price are selected;
// the description column is never read here (it holds planted test content).
import { Suspense } from "react";
import Link from "next/link";
import { connection } from "next/server";

type Hotel = {
  id: number | string;
  name: string;
  city: string;
  price_per_night: number | string | null;
};

// Card look shared by hotel cards, the skeleton and the quiet message card.
const CARD_CLASS = "rounded-[14px] border border-border bg-card px-5 py-4";

// Indian digit grouping: 4500 -> "4,500", 125000 -> "1,25,000".
const priceFormat = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });

function formatPrice(value: Hotel["price_per_night"]): string {
  const amount = typeof value === "string" ? Number(value) : value;
  if (amount === null || !Number.isFinite(amount)) return "Price on request";
  return `₹${priceFormat.format(amount)} per night`;
}

export default function Home() {
  return (
    <div className="mx-auto flex w-full max-w-5xl flex-1 flex-col px-5 sm:px-6">
      <header className="flex items-center justify-between gap-4 py-3">
        <span className="text-[20px] font-semibold tracking-tight">TripLite</span>
        <Link
          href="/report/run_001"
          className="inline-flex min-h-11 items-center rounded-md px-1 text-[15px] font-medium text-link underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background focus-visible:outline-none"
        >
          Sample security report
        </Link>
      </header>

      <main className="flex flex-1 flex-col gap-8 pt-8 pb-12">
        <div className="flex flex-col gap-2">
          <h1 className="text-[34px] leading-tight font-bold tracking-tight">
            Find your next stay
          </h1>
          <p className="text-[17px] text-muted-foreground">
            Hotels across India, from budget to boutique.
          </p>
        </div>

        <Suspense fallback={<HotelGridSkeleton />}>
          <HotelGrid />
        </Suspense>
      </main>

      <footer className="border-t border-border py-6 text-[13px] text-muted-foreground">
        TripLite is a demo app used as a test target for the Pehredaar security agent. All data
        is synthetic.
      </footer>
    </div>
  );
}

// Reads hotels at request time. Never throws: any failure shows a quiet card.
async function HotelGrid() {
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
    <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {hotels.map((hotel) => (
        <li key={hotel.id}>
          <article className={`${CARD_CLASS} flex h-full flex-col gap-1`}>
            <h2 className="text-[17px] leading-snug font-semibold">{hotel.name}</h2>
            <p className="text-[15px] text-muted-foreground">{hotel.city}</p>
            <p className="mt-2 text-[15px]">{formatPrice(hotel.price_per_night)}</p>
          </article>
        </li>
      ))}
    </ul>
  );
}

function HotelGridSkeleton() {
  return (
    <ul
      aria-label="Loading hotels"
      className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3"
    >
      {Array.from({ length: 6 }, (_, index) => (
        <li key={index} className={`${CARD_CLASS} flex flex-col gap-2`}>
          <div className="h-5 w-3/4 animate-pulse rounded-md bg-muted motion-reduce:animate-none" />
          <div className="h-4 w-1/3 animate-pulse rounded-md bg-muted motion-reduce:animate-none" />
          <div className="mt-2 h-4 w-1/2 animate-pulse rounded-md bg-muted motion-reduce:animate-none" />
        </li>
      ))}
    </ul>
  );
}

function QuietCard({ children }: { children: React.ReactNode }) {
  return <p className={`${CARD_CLASS} text-[15px] text-muted-foreground`}>{children}</p>;
}
