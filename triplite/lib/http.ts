// Small helpers shared by the API routes.
// errorResponse keeps every error in the contract shape { "error": "message" };
// parseId and readJson turn untrusted input into safe values (or null).

export function errorResponse(status: number, message: string): Response {
  return Response.json({ error: message }, { status });
}

// Accepts "41" or 41; returns a positive integer, or null for anything else.
export function parseId(raw: unknown): number | null {
  const value = typeof raw === "string" && raw.trim() !== "" ? Number(raw) : raw;
  if (typeof value !== "number" || !Number.isInteger(value) || value <= 0) {
    return null;
  }
  return value;
}

// Reads a JSON object body. Returns null if the body is missing, not JSON,
// or not an object, so routes can answer 400 instead of crashing.
export async function readJson(
  request: Request,
): Promise<Record<string, unknown> | null> {
  try {
    const body: unknown = await request.json();
    if (typeof body !== "object" || body === null || Array.isArray(body)) {
      return null;
    }
    return body as Record<string, unknown>;
  } catch {
    return null;
  }
}
