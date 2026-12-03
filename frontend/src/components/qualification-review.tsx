import { useEffect, useState } from "react";
import { LoaderCircle } from "lucide-react";
import { distributionApi, type QualificationWorkspace } from "@/lib/distribution-api";
import { Button } from "@/components/ui/button";

export function QualificationReview({ eventId, submissionId, sourceRunId }: {
  eventId: string; submissionId: string; sourceRunId: string;
}) {
  const [workspace, setWorkspace] = useState<QualificationWorkspace>();
  const [selection, setSelection] = useState<Record<number, string>>({});
  const [outcome, setOutcome] = useState<Record<number, "pass" | "fail" | "pending">>({});
  const [reason, setReason] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function refresh() {
    try {
      const result = await distributionApi.qualification(eventId, submissionId, sourceRunId);
      setWorkspace(result);
      setSelection((current) => Object.fromEntries(result.answers.map((answer) => [answer.answer_index,
        current[answer.answer_index] ?? (result.questions.some((question) => question.question_code === answer.suggested_question_code)
          ? answer.suggested_question_code! : "")])));
      setError("");
    } catch (issue) { setError(issue instanceof Error ? issue.message : "Could not load qualification review."); }
  }

  useEffect(() => { void refresh(); }, [eventId, submissionId, sourceRunId]);

  async function decide(index: number) {
    const rationale = reason[index]?.trim() ?? "";
    if (!selection[index] || rationale.length < 5) { setError("Select a criterion and enter a review reason."); return; }
    setBusy(true); setError("");
    try {
      const updated = await distributionApi.decideQualificationAnswer(eventId, submissionId, sourceRunId,
        index, selection[index], outcome[index] ?? "pending", rationale);
      setWorkspace(updated);
    } catch (issue) { setError(issue instanceof Error ? issue.message : "Could not save qualification review."); }
    finally { setBusy(false); }
  }

  return <section className="space-y-3 rounded-lg border border-violet-200 bg-violet-50/40 p-3" aria-label="Supplier qualification review">
    <div><h4 className="text-sm font-semibold text-slate-900">Supplier qualification</h4>
      <p className="text-xs text-slate-600">Extracted answers are proposals. Only buyer decisions determine eligibility.</p></div>
    {error && <p role="alert" className="rounded bg-rose-50 p-2 text-xs text-rose-800">{error}</p>}
    {!workspace && !error && <p className="text-xs text-slate-500">Loading qualification review…</p>}
    {workspace && <>
      <p className="text-xs font-semibold">Mandatory criteria status: <span className={workspace.status === "pass" ? "text-emerald-700" : workspace.status === "fail" ? "text-rose-700" : "text-amber-800"}>{workspace.status.replaceAll("_", " ")}</span></p>
      {!workspace.answers.length && <p className="rounded bg-amber-50 p-2 text-xs text-amber-900">No questionnaire answers were extracted. Mandatory criteria remain pending.</p>}
      {workspace.answers.map((answer) => {
        const question = workspace.questions.find((item) => item.question_code === selection[answer.answer_index]);
        return <div key={answer.answer_index} className="space-y-2 rounded border border-slate-200 bg-white p-3 text-xs">
          <p className="font-medium">Supplier answer {answer.answer_index + 1}: {answer.answer_text ?? "Not stated"}</p>
          <p className="text-slate-600">Source reference: {answer.question_reference ?? "Not stated"} · suggested code {answer.suggested_question_code ?? "none"} ({answer.mapping_status})</p>
          <p className={answer.evidence_checked ? "text-emerald-700" : "text-amber-800"}>Documentary evidence {answer.evidence_checked ? "checked" : "requires review"}</p>
          {answer.decision && <p className="rounded bg-slate-50 p-2">Latest buyer decision: {answer.decision} — {answer.decision_reason}</p>}
          <div className="grid gap-2 sm:grid-cols-3">
            <label className="space-y-1">RFx questionnaire criterion
              <select className="w-full rounded border bg-white px-2 py-1.5" value={selection[answer.answer_index] ?? ""}
                onChange={(event) => setSelection((current) => ({ ...current, [answer.answer_index]: event.target.value }))}>
                <option value="">Choose criterion</option>{workspace.questions.map((item) => <option key={item.id} value={item.question_code}>{item.question_code} · {item.prompt}{item.mandatory ? " (mandatory)" : ""}</option>)}
              </select>
            </label>
            <label className="space-y-1">Buyer outcome
              <select className="w-full rounded border bg-white px-2 py-1.5" value={outcome[answer.answer_index] ?? "pending"}
                onChange={(event) => setOutcome((current) => ({ ...current, [answer.answer_index]: event.target.value as "pass" | "fail" | "pending" }))}>
                <option value="pending">Pending review</option><option value="pass">Pass criterion</option><option value="fail">Fail criterion</option>
              </select>
            </label>
            <label className="space-y-1">Reason
              <input className="w-full rounded border px-2 py-1.5" value={reason[answer.answer_index] ?? ""}
                onChange={(event) => setReason((current) => ({ ...current, [answer.answer_index]: event.target.value }))} placeholder="Evidence reviewed or issue found" />
            </label>
          </div>
          {question?.evidence_required && (outcome[answer.answer_index] ?? "pending") === "pass" && !answer.evidence_checked &&
            <p className="text-rose-700">A pass is blocked until source evidence is checked.</p>}
          <Button size="sm" variant="outline" onClick={() => void decide(answer.answer_index)} disabled={busy || !selection[answer.answer_index] || (reason[answer.answer_index]?.trim().length ?? 0) < 5}>
            {busy && <LoaderCircle size={14} className="animate-spin" />} Save buyer decision
          </Button>
        </div>;
      })}
      {!!workspace.criteria.length && <ul className="space-y-1 text-xs">{workspace.criteria.map((criterion) => <li key={criterion.question_id} className="rounded bg-white px-2 py-1">
        {criterion.question_code}: {criterion.outcome ?? "pending"} — {criterion.reason}
      </li>)}</ul>}
    </>}
  </section>;
}
