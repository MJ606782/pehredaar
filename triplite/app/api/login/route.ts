// POST /api/login: logs in a test user (tester1 to tester5) and returns their token.
// Passwords are plaintext because all data is synthetic. The same 401 message is
// used for an unknown user and a wrong password, so neither can be told apart.
import { supabase } from "@/lib/supabase";
import { errorResponse, readJson } from "@/lib/http";

export async function POST(request: Request) {
  const body = await readJson(request);
  const username = body?.username;
  const password = body?.password;

  if (typeof username !== "string" || !username || typeof password !== "string" || !password) {
    return errorResponse(400, "username and password are required");
  }

  const { data: user, error } = await supabase
    .from("users")
    .select("password, token")
    .eq("username", username)
    .maybeSingle();

  if (error) return errorResponse(500, "database error");
  if (!user || user.password !== password) {
    return errorResponse(401, "wrong username or password");
  }

  return Response.json({ token: user.token });
}
