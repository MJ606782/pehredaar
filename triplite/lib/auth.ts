// Looks up the caller from the "Authorization: Bearer <token>" header.
// The token is the one /api/login returns; it is matched against users.token.
// Returns { id, username } or null (the route then answers 401).
import "server-only";
import { supabase } from "@/lib/supabase";

export type AuthUser = {
  id: number;
  username: string;
};

export async function getUser(request: Request): Promise<AuthUser | null> {
  const header = request.headers.get("authorization");
  if (!header || !header.startsWith("Bearer ")) return null;

  const token = header.slice("Bearer ".length).trim();
  if (!token) return null;

  // Only select safe columns: password and token never leave this function.
  const { data, error } = await supabase
    .from("users")
    .select("id, username")
    .eq("token", token)
    .maybeSingle();

  if (error || !data) return null;
  return { id: data.id, username: data.username };
}
