"use server";
// Server action behind the Approve / Reject buttons on the report page.
// Server actions can be called by any direct POST, so every input is checked
// here again and the 15-minute rule is enforced in the database query itself.
// NOTE: TripLite has no admin login yet, so anyone with the page URL can decide.
import { revalidatePath } from "next/cache";
import { supabase } from "@/lib/supabase";
import { APPROVAL_TIMEOUT_MS } from "@/lib/report-data";

export async function decideApproval(formData: FormData): Promise<void> {
  const approvalId = formData.get("approval_id");
  const decisionInput = formData.get("decision");
  if (typeof approvalId !== "string" || approvalId === "") return;
  const decision =
    decisionInput === "approved" || decisionInput === "rejected" ? decisionInput : null;
  if (!decision) return;

  const cutoff = new Date(Date.now() - APPROVAL_TIMEOUT_MS).toISOString();

  // Only a still-pending, not-yet-expired approval can change. A second click,
  // or a click after 15 minutes, matches no row and does nothing.
  const { data, error } = await supabase
    .from("approvals")
    .update({ decision, decided_at: new Date().toISOString() })
    .eq("id", approvalId)
    .eq("decision", "pending")
    .gte("created_at", cutoff)
    .select("run_id");
  if (error) throw new Error(`approval update failed: ${error.message}`);

  // Revalidate using the run id stored in the database, not one sent by the browser.
  const row: unknown = data?.[0];
  if (typeof row === "object" && row !== null && "run_id" in row && typeof row.run_id === "string") {
    revalidatePath(`/report/${row.run_id}`);
  }
}
