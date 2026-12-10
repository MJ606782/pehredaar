// GET /api/bookings/:id: returns one booking to a logged-in user.
// Holds planted Bug A: any logged-in user can read any booking, because the
// query never checks that the booking belongs to the caller (so there is no 403).
import { getUser } from "@/lib/auth";
import { supabase } from "@/lib/supabase";
import { errorResponse, parseId } from "@/lib/http";

export async function GET(request: Request, ctx: RouteContext<"/api/bookings/[id]">) {
  const user = await getUser(request);
  if (!user) return errorResponse(401, "missing or unknown token");

  const { id: rawId } = await ctx.params;
  const id = parseId(rawId);
  if (id === null) return errorResponse(400, "id must be a number");

  // PLANTED BUG for demo - do not fix
  // Bug A: fetched by id only; booking.user_id is never compared with user.id.
  const { data: booking, error } = await supabase
    .from("bookings")
    .select("id, user_id, hotel_id, guest_name, phone, check_in, nights, amount_paid")
    .eq("id", id)
    .maybeSingle();

  if (error) return errorResponse(500, "database error");
  if (!booking) return errorResponse(404, "booking not found");

  return Response.json(booking);
}
