import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { MailNotice } from "@/components/supplier-mailbox";
import { distributionApi, type DeliveryCoverageWorkspace } from "@/lib/distribution-api";

export function DeliveryCoverageReview({ eventId, submissionId, sourceRunId }: {
  eventId: string; submissionId: string; sourceRunId: string;
}) {
  const [workspace, setWorkspace] = useState<DeliveryCoverageWorkspace>();
  const [reasons, setReasons] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    distributionApi.deliveryCoverage(eventId, submissionId, sourceRunId)
      .then((value) => { if (active) setWorkspace(value); })
      .catch((issue: Error) => { if (active) setError(issue.message); });
    return () => { active = false; };
  }, [eventId, submissionId, sourceRunId]);

  async function decide(index: number, outcome: "covered" | "not_covered" | "defer") {
    const reason = reasons[index] ?? "";
    if (reason.trim().length < 5) return;
    setBusy(index); setError("");
    try {
      setWorkspace(await distributionApi.decideDeliveryCoverage(eventId, submissionId, sourceRunId, index, outcome, reason));
      setReasons((current) => ({ ...current, [index]: "" }));
    } catch (issue) { setError(issue instanceof Error ? issue.message : "Could not save delivery coverage review."); }
    finally { setBusy(null); }
  }

  if (!workspace || workspace.locations.length === 0) return error ? <MailNotice error text={error} /> : null;
  return <Card className="space-y-3 border-indigo-100 p-4" aria-label="Supplier delivery coverage review">
    <div><h3 className="text-sm font-semibold">Delivery coverage · buyer review</h3>
      <p className="mt-1 text-xs text-slate-600">Confirm each RFx warehouse only when the checked supplier wording supports it. A decision applies to this response revision and source run.</p></div>
    {error && <MailNotice error text={error} />}
    <ul className="space-y-3">{workspace.locations.map((location, index) => <li key={location.location} className="space-y-2 rounded border p-3 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2"><strong>{location.location} · RFx allocation {location.percentage}%</strong>
        <span className={location.outcome === "covered" ? "text-emerald-800" : location.outcome === "not_covered" ? "text-rose-800" : "text-amber-800"}>{location.outcome.replaceAll("_", " ")} · evidence {location.evidence_status.replaceAll("_", " ")}</span></div>
      <p className="whitespace-pre-wrap text-slate-700">{location.raw_source_value ?? "Supplier did not provide a checked delivery-location statement."}</p>
      {location.reason && <p className="text-slate-600">Previous review: {location.reason}</p>}
      <label className="block space-y-1">Review reason<input className="w-full rounded border px-2 py-1.5" maxLength={1000}
        value={reasons[index] ?? ""} onChange={(event) => setReasons((current) => ({ ...current, [index]: event.target.value }))}
        placeholder="Explain the source-backed coverage decision" /></label>
      <div className="flex flex-wrap gap-2"><Button size="sm" variant="outline" disabled={busy !== null || location.evidence_status !== "checked" || (reasons[index] ?? "").trim().length < 5} onClick={() => void decide(index, "covered")}>Confirm coverage</Button>
        <Button size="sm" variant="outline" disabled={busy !== null || location.evidence_status !== "checked" || (reasons[index] ?? "").trim().length < 5} onClick={() => void decide(index, "not_covered")}>Confirm not covered</Button>
        <Button size="sm" variant="outline" disabled={busy !== null || (reasons[index] ?? "").trim().length < 5} onClick={() => void decide(index, "defer")}>Defer</Button>
        {busy === index && <span role="status" className="self-center">Saving…</span>}</div>
    </li>)}</ul>
  </Card>;
}
