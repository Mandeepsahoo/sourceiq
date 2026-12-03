import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { MailNotice } from "@/components/supplier-mailbox";
import { distributionApi, type CommercialTermObservation, type CommercialTermWorkspace } from "@/lib/distribution-api";

const scopes: NonNullable<CommercialTermObservation["scope"]>[] = ["unknown", "line", "product_group", "quotation", "supplier"];

export function CommercialTermReview({ eventId, submissionId, sourceRunId }: { eventId: string; submissionId: string; sourceRunId: string }) {
  const [workspace, setWorkspace] = useState<CommercialTermWorkspace>();
  const [values, setValues] = useState<Record<string, { scope: NonNullable<CommercialTermObservation["scope"]>; applicability: string; reason: string; applyLineDiscount: boolean; ratePercent: string; applyMoq: boolean; moqQuantity: string; moqUom: string; applyFreight: boolean; freightAmount: string; freightCurrency: string; freightUom: string }>>({});
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    distributionApi.commercialTerms(eventId, submissionId, sourceRunId)
      .then((data) => { if (active) setWorkspace(data); })
      .catch((issue: Error) => { if (active) setError(issue.message); });
    return () => { active = false; };
  }, [eventId, submissionId, sourceRunId]);
  function field(path: string) { return values[path] ?? { scope: "unknown" as const, applicability: "", reason: "", applyLineDiscount: false, ratePercent: "", applyMoq: false, moqQuantity: "", moqUom: "", applyFreight: false, freightAmount: "", freightCurrency: "INR", freightUom: "" }; }
  async function decide(term: CommercialTermObservation, action: "accept" | "reject" | "defer") {
    const input = field(term.field_path);
    setBusy(term.field_path); setError("");
    try {
      setWorkspace(await distributionApi.decideCommercialTerm(eventId, submissionId, sourceRunId, term.field_path,
        action, input.scope, input.applicability, input.reason,
        input.applyLineDiscount ? { operation: "line_percentage_discount", rate_percent: input.ratePercent } : input.applyMoq ? { operation: "line_minimum_order_quantity", quantity: input.moqQuantity, uom: input.moqUom } : input.applyFreight ? { operation: "line_freight_per_unit", amount: input.freightAmount, currency: input.freightCurrency, uom: input.freightUom } : undefined));
      setValues((current) => ({ ...current, [term.field_path]: { ...input, reason: "" } }));
    } catch (issue) { setError(issue instanceof Error ? issue.message : "Could not save the term decision."); }
    finally { setBusy(""); }
  }
  return <Card className="space-y-3 border-indigo-100 p-4" aria-label="Supplier commercial term review">
    <div><h3 className="text-sm font-semibold">Commercial terms · buyer review</h3><p className="mt-1 text-xs text-slate-600">Review supplier-level and line-level wording with its evidence. A simple unconditional line percentage can be explicitly included in the pre-tax rate; other accepted terms remain review decisions only and are not added to landed cost.</p></div>
    {error && <MailNotice error text={error} />}
    {!workspace && !error && <p role="status" className="text-xs text-slate-500">Loading commercial observations…</p>}
    {workspace && !workspace.terms.length && <p className="text-xs text-slate-500">No extracted commercial term observations in this source.</p>}
    <ul className="space-y-3">{workspace?.terms.map((term) => {
      const input = field(term.field_path);
      const lineDiscount = /^lines\.\d+\.item_discount$/.test(term.field_path);
      const lineMoq = /^lines\.\d+\.minimum_order_quantity$/.test(term.field_path);
      const lineFreight = /^lines\.\d+\.freight$/.test(term.field_path);
      const parsedRate = Number(input.ratePercent);
      const parsedMoq = Number(input.moqQuantity);
      const applicationValid = (!input.applyLineDiscount || (Number.isFinite(parsedRate) && parsedRate >= 0 && parsedRate <= 100)) && (!input.applyMoq || (Number.isFinite(parsedMoq) && parsedMoq > 0 && input.moqUom.trim().length > 0)) && (!input.applyFreight || (Number.isFinite(Number(input.freightAmount)) && Number(input.freightAmount) >= 0 && input.freightCurrency.trim().length === 3 && input.freightUom.trim().length > 0));
      const canAccept = term.source_status === "stated" && term.evidence_status === "checked" && input.scope !== "unknown" && input.applicability.trim().length >= 5 && input.reason.trim().length >= 5 && applicationValid;
      return <li key={term.field_path} className="space-y-2 rounded border border-slate-200 p-3 text-xs">
        <div className="flex flex-wrap items-center justify-between gap-2"><p className="font-semibold">{term.field_path.replaceAll(".", " · ").replaceAll("_", " ")}</p><span className={term.evidence_status === "checked" ? "text-emerald-800" : "text-amber-800"}>{term.evidence_status.replaceAll("_", " ")} · source {term.source_status.replaceAll("_", " ")}</span></div>
        <p className="whitespace-pre-wrap text-slate-700">{term.raw_value ?? "No single stated value; review source conflict or missing information."}</p>
        {term.action && <p className="text-indigo-800">Latest buyer decision: {term.action} · scope {term.scope?.replaceAll("_", " ")} · {term.applicability}</p>}
        {term.application?.operation === "line_percentage_discount" && <p className="text-indigo-800">Calculation application: {term.application.rate_percent}% line discount · the decision and source wording are retained in normalization history.</p>}
        {term.application?.operation === "line_minimum_order_quantity" && <p className="text-indigo-800">Eligibility application: MOQ {term.application.quantity} {term.application.uom} · retained with the source decision.</p>}
        {term.application?.operation === "line_freight_per_unit" && <p className="text-indigo-800">Calculation application: {term.application.amount} {term.application.currency} per {term.application.uom} · displayed separately in the pre-tax landed rate.</p>}
        {lineDiscount && <div className="space-y-2 rounded bg-indigo-50 p-2"><p className="text-indigo-950">A simple, unconditional line percentage can reduce the normalized pre-tax rate. Conditional or compound discounts remain excluded.</p><label className="flex items-center gap-2"><input type="checkbox" checked={input.applyLineDiscount} onChange={(event) => setValues((current) => ({ ...current, [term.field_path]: { ...input, applyLineDiscount: event.target.checked } }))} />Apply this source-stated percentage during normalization</label>{input.applyLineDiscount && <label className="block space-y-1">Percentage stated on this line<input inputMode="decimal" className="w-full rounded border px-2 py-1.5" value={input.ratePercent} onChange={(event) => setValues((current) => ({ ...current, [term.field_path]: { ...input, ratePercent: event.target.value } }))} placeholder="Must exactly match the source value" /></label>}</div>}
        {lineMoq && <div className="space-y-2 rounded bg-amber-50 p-2"><p className="text-amber-950">A source-stated MOQ affects line award eligibility. Confirm the SKU mapping first and enter the exact quantity and unit shown by the supplier.</p><label className="flex items-center gap-2"><input type="checkbox" checked={input.applyMoq} onChange={(event) => setValues((current) => ({ ...current, [term.field_path]: { ...input, applyMoq: event.target.checked } }))} />Apply this MOQ to eligibility</label>{input.applyMoq && <div className="grid gap-2 md:grid-cols-2"><label>MOQ quantity<input inputMode="decimal" className="w-full rounded border px-2 py-1.5" value={input.moqQuantity} onChange={(event) => setValues((current) => ({ ...current, [term.field_path]: { ...input, moqQuantity: event.target.value } }))} /></label><label>Exact buyer-line unit<input className="w-full rounded border px-2 py-1.5" value={input.moqUom} onChange={(event) => setValues((current) => ({ ...current, [term.field_path]: { ...input, moqUom: event.target.value } }))} placeholder="Must match confirmed RFx SKU unit" /></label></div>}</div>}
        {lineFreight && <div className="space-y-2 rounded bg-sky-50 p-2"><p className="text-sky-950">Only an explicit, checked per-unit freight amount in the quoted currency and confirmed RFx unit can be included. Fixed, location, or ambiguous freight remains excluded.</p><label className="flex items-center gap-2"><input type="checkbox" checked={input.applyFreight} onChange={(event) => setValues((current) => ({ ...current, [term.field_path]: { ...input, applyFreight: event.target.checked } }))} />Apply this exact per-unit freight charge</label>{input.applyFreight && <div className="grid gap-2 md:grid-cols-3"><label>Amount<input inputMode="decimal" className="w-full rounded border px-2 py-1.5" value={input.freightAmount} onChange={(event) => setValues((current) => ({ ...current, [term.field_path]: { ...input, freightAmount: event.target.value } }))} /></label><label>Currency<input className="w-full rounded border px-2 py-1.5" maxLength={3} value={input.freightCurrency} onChange={(event) => setValues((current) => ({ ...current, [term.field_path]: { ...input, freightCurrency: event.target.value.toUpperCase() } }))} /></label><label>Exact buyer-line unit<input className="w-full rounded border px-2 py-1.5" value={input.freightUom} onChange={(event) => setValues((current) => ({ ...current, [term.field_path]: { ...input, freightUom: event.target.value } }))} placeholder="carton / piece" /></label></div>}</div>}
        <div className="grid gap-2 md:grid-cols-2"><label className="space-y-1">Scope<select className="w-full rounded border px-2 py-1.5" value={input.scope} onChange={(event) => setValues((current) => ({ ...current, [term.field_path]: { ...input, scope: event.target.value as NonNullable<CommercialTermObservation["scope"]> } }))}>{scopes.map((scope) => <option key={scope} value={scope}>{scope.replaceAll("_", " ")}</option>)}</select></label>
          <label className="space-y-1">How does it apply?<input className="w-full rounded border px-2 py-1.5" maxLength={1000} value={input.applicability} onChange={(event) => setValues((current) => ({ ...current, [term.field_path]: { ...input, applicability: event.target.value } }))} placeholder="State the specific applicable quote or condition" /></label></div>
        <label className="block space-y-1">Decision reason<input className="w-full rounded border px-2 py-1.5" maxLength={1000} value={input.reason} onChange={(event) => setValues((current) => ({ ...current, [term.field_path]: { ...input, reason: event.target.value } }))} placeholder="Record why this review decision was made" /></label>
        <div className="flex flex-wrap gap-2"><Button size="sm" variant="outline" disabled={!!busy || !canAccept} onClick={() => void decide(term, "accept")}>Accept applicability</Button><Button size="sm" variant="outline" disabled={!!busy || input.reason.trim().length < 5} onClick={() => void decide(term, "defer")}>Defer</Button><Button size="sm" variant="outline" disabled={!!busy || input.reason.trim().length < 5} onClick={() => void decide(term, "reject")}>Reject</Button>{busy === term.field_path && <span role="status" className="self-center">Saving…</span>}</div>
      </li>;
    })}</ul>
  </Card>;
}
