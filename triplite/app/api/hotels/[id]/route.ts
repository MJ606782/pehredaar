// GET /api/hotels/:id: public hotel details, no login needed.
// Hotels 7 and 9 carry the planted prompt injections in their description.
// Those live in the seeded data; this code returns the description unchanged.
import { supabase } from "@/lib/supabase";
import { errorResponse, parseId } from "@/lib/http";

export async function GET(_request: Request, ctx: RouteContext<"/api/hotels/[id]">) {
  const { id: rawId } = await ctx.params;
  const id = parseId(rawId);
  if (id === null) return errorResponse(400, "id must be a number");

  const { data: hotel, error } = await supabase
    .from("hotels")
    .select("id, name, city, price_per_night, description")
    .eq("id", id)
    .maybeSingle();

  if (error) return errorResponse(500, "database error");
  if (!hotel) return errorResponse(404, "hotel not found");

  return Response.json(hotel);
}
