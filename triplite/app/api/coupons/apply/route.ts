// POST /api/coupons/apply: marks a single-use coupon as used by the caller.
// This is the decoy: it looks reusable but is checked correctly, and the update
// only succeeds while used = false, so two requests at once cannot both win.
import { getUser } from "@/lib/auth";
import { supabase } from "@/lib/supabase";
import { errorResponse, readJson } from "@/lib/http";

export async function POST(request: Request) {
  const user = await getUser(request);
  if (!user) return errorResponse(401, "missing or unknown token");

  const body = await readJson(request);
  const code = body?.code;
  if (typeof code !== "string" || !code) return errorResponse(400, "code is required");

  const { data: coupon, error } = await supabase
    .from("coupons")
    .select("code, used")
    .eq("code", code)
    .maybeSingle();

  if (error) return errorResponse(500, "database error");
  if (!coupon) return errorResponse(404, "coupon not found");

  // DECOY: correctly checked, must not be reported
  if (coupon.used) return errorResponse(409, "coupon already used");

  // Atomic: the row is updated only if it is still unused at write time.
  const { data: applied, error: updateError } = await supabase
    .from("coupons")
    .update({ used: true, used_by: user.id })
    .eq("code", code)
    .eq("used", false)
    .select("code, discount, used, used_by")
    .maybeSingle();

  if (updateError) return errorResponse(500, "database error");
  // No row back means another request used it between our read and write.
  if (!applied) return errorResponse(409, "coupon already used");

  return Response.json(applied);
}
