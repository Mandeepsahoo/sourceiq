import { useEffect, useState } from "react";
import { Check, LoaderCircle, RotateCw, X } from "lucide-react";
import { distributionApi, type NormalizationWorkspace, type QuoteFieldCorrection, type SkuMappingWorkspace } from "@/lib/distribution-api";
import { Button } from "@/components/ui/button";

export function SkuMappingReview({ eventId, submissionId, sourceRunId }: {
  eventId: string; submissionId: string; sourceRunId: string;
}) {
  const [workspace, setWorkspace] = useState<SkuMappingWorkspace>();
  const [selected, setSelected] = useState<Record<number, string>>({});
  const [reasons, setReasons] = useState<Record<number, string>>({});
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [normalization, setNormalization] = useState<NormalizationWorkspace>();
  const [fx, setFx] = useState<Record<number, { rate: string; asOf: string; reason: string }>>({});
  const [correction, setCorrection] = useState<Record<number, { field: QuoteFieldCorrection["field_name"]; value: string; reason: string }>>({});
  const [corrections, setCorrections] = useState<QuoteFieldCorrection[]>([]);

  async function refresh() {
    setLoading(true);
    try {
      const [result, correctionsResult] = await Promise.all([
        distributionApi.skuMappings(eventId, submissionId, sourceRunId),
        distributionApi.quoteCorrections(eventId, submissionId, sourceRunId),
      ]);
      setWorkspace(result);
      setCorrections(correctionsResult);
      setSelected((current) => {
        const next = { ...current };
        for (const row of result.mappings) {
          if (row.confirmed_rfx_line_id) next[row.line_index] = row.confirmed_rfx_line_id;
          else if (row.suggested_rfx_line_id) next[row.line_index] = row.suggested_rfx_line_id;
        }
        return next;
      });
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load SKU mapping review.");
    } finally { setLoading(false); }
  }

  useEffect(() => { void refresh(); }, [eventId, submissionId, sourceRunId]);

  async function propose() {
    setBusy(true); setError("");
    try {
      const result = await distributionApi.proposeSkuMappings(eventId, submissionId, sourceRunId);
      setWorkspace(result);
      setSelected(Object.fromEntries(result.mappings.map((row) => [row.line_index,
        row.confirmed_rfx_line_id ?? row.suggested_rfx_line_id ?? row.candidates[0]?.rfx_line_id ?? ""])));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not generate mapping suggestions.");
    } finally { setBusy(false); }
  }

  async function proposeSemantic() {
    setBusy(true); setError("");
    try {
      const result = await distributionApi.proposeSemanticSkuMappings(eventId, submissionId, sourceRunId);
      setWorkspace(result);
      setSelected((current) => ({ ...current, ...Object.fromEntries(result.mappings.map((row) => [row.line_index,
        row.confirmed_rfx_line_id ?? row.suggested_rfx_line_id ?? current[row.line_index] ?? ""])) }));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not generate AI semantic candidates.");
    } finally { setBusy(false); }
  }

  async function decide(lineIndex: number, action: "confirm" | "reject") {
    const reason = reasons[lineIndex]?.trim() ?? "";
    if (reason.length < 5) { setError("Add a short reason before recording the buyer decision."); return; }
    setBusy(true); setError("");
    try {
      await distributionApi.decideSkuMapping(eventId, submissionId, sourceRunId, lineIndex, action, reason,
        action === "confirm" ? selected[lineIndex] : undefined);
      await refresh();
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : "Could not save the buyer decision.");
    } finally { setBusy(false); }
  }

  async function normalize() {
    setBusy(true); setError("");
    try {
      const assumptions = Object.entries(fx).filter(([, value]) => value.rate || value.asOf || value.reason)
        .map(([line, value]) => ({ line_index: Number(line), target_per_source: value.rate,
          as_of: value.asOf, reason: value.reason }));
      setNormalization(await distributionApi.normalizeQuoteLines(eventId, submissionId, sourceRunId, assumptions));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not calculate quote normalization.");
    } finally { setBusy(false); }
  }

  async function saveCorrection(lineIndex: number) {
    const value = correction[lineIndex];
    if (!value || !value.value.trim() || value.reason.trim().length < 5) {
      setError("Enter the corrected value and a reason of at least five characters."); return;
    }
    setBusy(true); setError("");
    try {
      await distributionApi.correctQuoteField(eventId, submissionId, sourceRunId, lineIndex,
        value.field, value.value, value.reason);
      setCorrection((current) => ({ ...current, [lineIndex]: { ...current[lineIndex], value: "", reason: "" } }));
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not save the buyer correction.");
    } finally { setBusy(false); }
  }

  if (loading && !workspace) return <p className="text-xs text-slate-500">Loading SKU mapping review…</p>;

  return <section className="space-y-3 rounded-lg border border-indigo-200 bg-indigo-50/40 p-3" aria-label="SKU mapping review">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div><h4 className="text-sm font-semibold text-slate-900">Buyer SKU mapping</h4>
        <p className="text-xs text-slate-600">Suggestions are not accepted until a buyer records a decision. Technical conflicts remain blocked.</p></div>
      {!workspace?.mappings.length
        ? <Button size="sm" variant="outline" onClick={() => void propose()} disabled={busy}>
          {busy ? <LoaderCircle size={14} className="animate-spin" /> : <RotateCw size={14} />} Suggest SKU mappings
        </Button>
        : <div className="flex flex-wrap gap-2"><Button size="sm" variant="outline" onClick={() => void propose()} disabled={busy}>
          {busy ? <LoaderCircle size={14} className="animate-spin" /> : <RotateCw size={14} />} Refresh exact/spec suggestions
        </Button><Button size="sm" variant="outline" onClick={() => void proposeSemantic()} disabled={busy}>Ask AI for semantic candidates</Button></div>}
    </div>
    {error && <p role="alert" className="rounded bg-rose-50 p-2 text-xs text-rose-800">{error}</p>}
    {!!workspace?.mappings.length && <div className="space-y-3">
      {workspace.mappings.map((row) => {
        const confirmed = row.status === "buyer_confirmed";
        const rejected = row.status === "buyer_rejected";
        return <div key={row.id} className="space-y-2 rounded border border-slate-200 bg-white p-3">
          <div className="flex flex-wrap items-start justify-between gap-2 text-xs">
            <div><p className="font-semibold text-slate-900">{row.source_identifier || `Supplier line ${row.line_index + 1}`} · {row.raw_price ? `Raw price ${row.raw_price}` : "Price not stated"}</p>
              <p className="mt-0.5 text-slate-600">{row.source_description || "No description stated"}</p></div>
            <span className={`rounded px-2 py-1 font-medium ${confirmed ? "bg-emerald-100 text-emerald-800" : rejected ? "bg-slate-200 text-slate-700" : row.status === "specification_mismatch" ? "bg-rose-100 text-rose-800" : "bg-amber-100 text-amber-900"}`}>
              {row.status.replaceAll("_", " ")}
            </span>
          </div>
          <p className="text-xs text-slate-600">{row.rationale} · Source evidence {row.evidence_status.replaceAll("_", " ")}</p>
          {!!row.candidates.length && <div className="flex flex-wrap gap-2 text-xs">{row.candidates.map((candidate) => <span key={candidate.rfx_line_id} className="rounded bg-slate-100 px-2 py-1">
            {candidate.line_code} · advisory score {Math.round(candidate.score * 100)}/100 (not calibrated){candidate.specification_conflicts.length ? ` · conflicts: ${candidate.specification_conflicts.join(", ")}` : ""}
          </span>)}</div>}
          {!confirmed && !rejected && <>
            <label className="block space-y-1 text-xs font-medium text-slate-700">Buyer SKU
              <select aria-label={`Buyer SKU for supplier line ${row.line_index + 1}`} className="w-full rounded border border-slate-300 bg-white px-2 py-2"
                value={selected[row.line_index] ?? ""} onChange={(event) => setSelected((current) => ({ ...current, [row.line_index]: event.target.value }))}>
                <option value="">Select a buyer SKU</option>
                {workspace.canonical_lines.map((line) => <option key={line.id} value={line.id}>{line.line_code} · {line.description}</option>)}
              </select>
            </label>
            <label className="block space-y-1 text-xs font-medium text-slate-700">Decision reason
              <input className="w-full rounded border border-slate-300 px-2 py-2" minLength={5} maxLength={1000}
                value={reasons[row.line_index] ?? ""} onChange={(event) => setReasons((current) => ({ ...current, [row.line_index]: event.target.value }))}
                placeholder="Explain why this mapping is correct or rejected" />
            </label>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" onClick={() => void decide(row.line_index, "confirm")} disabled={busy || !selected[row.line_index] || (reasons[row.line_index]?.trim().length ?? 0) < 5}>
                <Check size={14} /> Confirm mapping
              </Button>
              <Button size="sm" variant="outline" onClick={() => void decide(row.line_index, "reject")} disabled={busy || (reasons[row.line_index]?.trim().length ?? 0) < 5}>
                <X size={14} /> Reject suggestion
              </Button>
            </div>
          </>}
          {(confirmed || rejected) && <p className="text-xs text-slate-600">Buyer decision: {row.decision_reason}. {row.history.length} decision event(s) retained.</p>}
          <details className="rounded border border-amber-200 bg-amber-50 p-2">
            <summary className="cursor-pointer text-xs font-medium text-amber-950">Record a buyer correction</summary>
            <p className="my-2 text-xs text-amber-900">This adds a reviewed value and audit record; the original extracted text is preserved.</p>
            <div className="grid gap-2 sm:grid-cols-3">
              <select aria-label={`Correction field for line ${row.line_index + 1}`} className="rounded border bg-white px-2 py-1.5 text-xs"
                value={correction[row.line_index]?.field ?? "quoted_price"} onChange={(event) => setCorrection((current) => ({ ...current,
                  [row.line_index]: { field: event.target.value as QuoteFieldCorrection["field_name"], value: current[row.line_index]?.value ?? "", reason: current[row.line_index]?.reason ?? "" } }))}>
                <option value="quoted_price">Quoted price</option><option value="original_currency">Currency</option><option value="pricing_basis">Pricing basis</option>
              </select>
              <input aria-label={`Corrected value for line ${row.line_index + 1}`} className="rounded border px-2 py-1.5 text-xs" value={correction[row.line_index]?.value ?? ""}
                onChange={(event) => setCorrection((current) => ({ ...current, [row.line_index]: { field: current[row.line_index]?.field ?? "quoted_price", value: event.target.value, reason: current[row.line_index]?.reason ?? "" } }))} placeholder="Corrected value" />
              <input aria-label={`Correction reason for line ${row.line_index + 1}`} className="rounded border px-2 py-1.5 text-xs" value={correction[row.line_index]?.reason ?? ""}
                onChange={(event) => setCorrection((current) => ({ ...current, [row.line_index]: { field: current[row.line_index]?.field ?? "quoted_price", value: current[row.line_index]?.value ?? "", reason: event.target.value } }))} placeholder="Reason for correction" />
            </div>
            <Button className="mt-2" size="sm" variant="outline" disabled={busy || !correction[row.line_index]?.value.trim() || (correction[row.line_index]?.reason.trim().length ?? 0) < 5}
              onClick={() => void saveCorrection(row.line_index)}>Save buyer correction</Button>
          </details>
          {!!corrections.filter((item) => item.line_index === row.line_index).length && <div className="rounded bg-emerald-50 p-2 text-xs text-emerald-950">
            <p className="font-medium">Buyer corrections applied in calculation history</p>
            {corrections.filter((item) => item.line_index === row.line_index).map((item) => <p key={item.id} className="mt-1">
              {item.field_name}: {item.original_value ?? "not stated"} → {item.corrected_value}. Reason: {item.reason}
            </p>)}
          </div>}
          {confirmed && <div className="grid gap-2 rounded bg-slate-50 p-2 sm:grid-cols-3">
            <label className="text-xs text-slate-700">FX rate (base currency per source currency)
              <input inputMode="decimal" className="mt-1 w-full rounded border px-2 py-1.5" value={fx[row.line_index]?.rate ?? ""}
                onChange={(event) => setFx((current) => ({ ...current, [row.line_index]: { rate: event.target.value, asOf: current[row.line_index]?.asOf ?? "", reason: current[row.line_index]?.reason ?? "" } }))} placeholder="Only if currency differs" />
            </label>
            <label className="text-xs text-slate-700">FX as-of date
              <input type="date" className="mt-1 w-full rounded border px-2 py-1.5" value={fx[row.line_index]?.asOf ?? ""}
                onChange={(event) => setFx((current) => ({ ...current, [row.line_index]: { rate: current[row.line_index]?.rate ?? "", asOf: event.target.value, reason: current[row.line_index]?.reason ?? "" } }))} />
            </label>
            <label className="text-xs text-slate-700">FX assumption reason
              <input className="mt-1 w-full rounded border px-2 py-1.5" value={fx[row.line_index]?.reason ?? ""}
                onChange={(event) => setFx((current) => ({ ...current, [row.line_index]: { rate: current[row.line_index]?.rate ?? "", asOf: current[row.line_index]?.asOf ?? "", reason: event.target.value } }))} placeholder="Source and approval context" />
            </label>
          </div>}
          {normalization?.items.find((item) => item.line_index === row.line_index) && (() => {
            const item = normalization.items.find((value) => value.line_index === row.line_index)!;
            return <div className="rounded border border-slate-200 bg-slate-50 p-2 text-xs">
              <p className="font-medium">Normalization {item.result.state.replaceAll("_", " ")} · {item.result.comparison_basis}</p>
              <p>Source: {item.result.source_amount ?? "unknown"} {item.result.source_currency ?? "currency unknown"} · {item.result.source_basis ?? "basis unknown"}</p>
              {item.result.gross_normalized_unit_rate !== null && item.result.line_discount_percent_applied !== null && <p>Buyer-reviewed line discount: {item.result.line_discount_percent_applied}% · gross rate {item.result.gross_normalized_unit_rate} · discount {item.result.line_discount_amount_per_unit} per unit · decision {item.applied_term_decision_id}</p>}
              {item.result.normalized_unit_rate !== null && <p>Calculated rate: {item.result.normalized_unit_rate} {normalization.base_currency} / {item.result.target_uom}</p>}
              {!!item.result.blockers.length && <ul className="mt-1 list-disc pl-4 text-rose-800">{item.result.blockers.map((blocker) => <li key={blocker}>{blocker}</li>)}</ul>}
              {!!item.result.excluded_terms.length && <ul className="mt-1 list-disc pl-4 text-amber-800">{item.result.excluded_terms.map((term) => <li key={term}>{term}</li>)}</ul>}
            </div>;
          })()}
        </div>;
      })}
      {!!workspace.not_quoted_line_codes.length && <p className="rounded bg-amber-50 p-2 text-xs text-amber-900">No candidate offer detected for: {workspace.not_quoted_line_codes.join(", ")}. No missing lines were generated.</p>}
      {!!workspace.mappings.some((row) => row.status === "buyer_confirmed") && <Button size="sm" onClick={() => void normalize()} disabled={busy}>
        {busy ? <LoaderCircle size={14} className="animate-spin" /> : null} Calculate reviewed quote rates
      </Button>}
      {workspace.mappings.some((row) => row.candidates.some((candidate) => candidate.specification_conflicts.length)) &&
        <p className="text-xs text-rose-800">One or more technical conflicts must be resolved before a buyer can use that offer in normalization.</p>}
    </div>}
  </section>;
}
