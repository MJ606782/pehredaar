// Server-only Supabase client for TripLite's API routes.
// It uses the service role key, which bypasses row-level security, so it must
// never be imported from client code ("server-only" makes the build fail if it is).
import "server-only";
import { createClient } from "@supabase/supabase-js";

const url = process.env.SUPABASE_URL;
const serviceRoleKey = process.env.SUPABASE_SERVICE_ROLE_KEY;

if (!url || !serviceRoleKey) {
  throw new Error(
    "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set (see triplite/.env.local)",
  );
}

export const supabase = createClient(url, serviceRoleKey, {
  // API routes are stateless: no browser session to store or refresh.
  auth: { persistSession: false, autoRefreshToken: false },
});
