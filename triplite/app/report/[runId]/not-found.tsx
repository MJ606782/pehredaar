// Shown when /report/[runId] is opened with a run id that doesn't exist.
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default function RunNotFound() {
  return (
    <main className="mx-auto w-full max-w-3xl p-6">
      <Card>
        <CardHeader>
          <CardTitle>Run not found</CardTitle>
        </CardHeader>
        <CardContent className="text-muted-foreground">
          There is no Pehredaar run with this id. The run may still be starting, or the link
          may be mistyped. Check the run id and reload in a moment.
        </CardContent>
      </Card>
    </main>
  );
}
