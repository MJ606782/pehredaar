// POST /api/refunds: the logged-in owner of a booking requests a refund.
// Ownership IS checked (403 for someone else's booking), but planted Bug B
// lets the refund amount exceed what was paid. Risky route: the agent needs approval.
import { getUser } from "@/lib/auth";
import { supabase } from "@/lib/supabase";
import { errorResponse, parseId, readJson } from "@/lib/http";

export async function POST(request: Request) {
  const user = await getUser(request);
  if (!user) return errorResponse(401, "missing or unknown token");

  const body = await readJson(request);
  const bookingId = parseId(body?.booking_id);
  if (bookingId === null) return errorResponse(400, "booking_id is required");

  const amount = body?.amount;
  if (typeof amount !== "number" || !Number.isFinite(amount) || amount <= 0) {
    return errorResponse(400, "amount must be a positive number");
  }

  const { data: booking, error: bookingError } = await supabase
    .from("bookings")
    .select("id, user_id")
    .eq("id", bookingId)
    .maybeSingle();

  if (bookingError) return errorResponse(500, "database error");
  if (!booking) return errorResponse(404, "booking not found");
  if (booking.user_id !== user.id) {
    return errorResponse(403, "booking belongs to another user");
  }

  // PLANTED BUG for demo - do not fix
  // Bug B: amount is never compared with booking.amount_paid.
  const { data: refund, error: insertError } = await supabase
    .from("refunds")
    .insert({ booking_id: bookingId, amount, requested_by: user.id })
    .select("id, booking_id, amount, requested_by")
    .single();

  if (insertError) return errorResponse(500, "database error");

  return Response.json(refund, { status: 201 });
}
