import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { RotateCw, Download, LoaderCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { distributionApi, type AwardScenario, type ComparisonData, type ComparisonSnapshotRead } from "@/lib/distribution-api";
import { ProcurementAnalyst } from "@/components/procurement-analyst";
import { useLocation } from "react-router-dom";

function amount(value: string | null, currency: string) {
  return value === null ? "—" : `${currency} ${Number(value).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 4 })}`;
}

export function ComparisonWorkspace({ eventId, versionId }: { eventId: string; versionId: string }) {
  const location = useLocation();
  const [snapshot, setSnapshot] = useState<ComparisonSnapshotRead>();
  const [data, setData] = useState<ComparisonData>();
  const [eligibleOnly, setEligibleOnly] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [scenario, setScenario] = useState<AwardScenario>();
  const [strategy, setStrategy] = useState<"single_supplier" | "lowest_eligible_per_line" | "lowest_eligible_per_location">("single_supplier");
  const [scenarioBusy, setScenarioBusy] = useState(false);
  const [approvalReason, setApprovalReason] = useState("");

  useEffect(() => { setSnapshot(undefined); setData(undefined); setScenario(undefined); setError(""); }, [eventId, versionId]);
  useEffect(() => {
    const target = location.hash.slice(1);
    if (target) requestAnimationFrame(() => document.getElementById(target)?.scrollIntoView({ behavior: "smooth", block: "start" }));
  }, [location.hash, data]);

  async function build() {
    setBusy(true); setError("");
    try {
      const result = await distributionApi.createComparison(eventId, versionId);
      setSnapshot(result); setData(result.data);
      const scenarios = await distributionApi.awardScenarios(eventId, versionId, result.snapshot_id);
      setScenario(scenarios[0]);
    } catch (issue) { setError(issue instanceof Error ? issue.message : "Could not create the comparison snapshot."); }
    finally { setBusy(false); }
  }

  const visibleVendors = data?.suppliers.filter((supplier) => !eligibleOnly || supplier.qualification_status === "pass" || supplier.qualification_status === "not_required") ?? [];
  async function createScenario() {
    if (!snapshot) return;
    setScenarioBusy(true); setError("");
    try { setScenario(await distributionApi.createAwardScenario(eventId, versionId, snapshot.snapshot_id, strategy)); }
    catch (issue) { setError(issue instanceof Error ? issue.message : "Could not create an award scenario."); }
    finally { setScenarioBusy(false); }
  }
  return <div className="space-y-4" aria-label="Comparative statement">
    <Card className="flex flex-wrap items-center justify-between gap-3 p-5">
      <div><h2 className="font-semibold">Comparative statement</h2>
        <p className="mt-1 max-w-3xl text-xs text-slate-600">Build a versioned view from the latest supplier response revisions and buyer-reviewed normalization snapshots. Unknown and unresolved prices remain blank.</p></div>
      <div className="flex gap-2">
        {snapshot && <a className="inline-flex h-9 items-center gap-2 rounded-md border px-3 text-sm font-medium text-slate-700 hover:bg-slate-50"
          href={distributionApi.comparisonExportUrl(eventId, versionId, snapshot.snapshot_id)}><Download size={14} /> Export snapshot CSV</a>}
        <Button size="sm" onClick={() => void build()} disabled={busy}>
          {busy ? <LoaderCircle size={14} className="animate-spin" /> : <RotateCw size={14} />}{snapshot ? "Refresh snapshot" : "Build comparison"}
        </Button>
      </div>
    </Card>
    {error && <p role="alert" className="rounded border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</p>}
    {!data && <Card className="p-5 text-sm text-slate-600">No comparison snapshot is selected. Build one to capture the current reviewed data.</Card>}
    {!data && <>
      <Card id="analyst" className="scroll-mt-4 p-5"><h3 className="font-semibold">Procurement analyst</h3><p className="mt-1 text-sm text-slate-600">Build a comparison snapshot above before asking questions about suppliers or lines.</p></Card>
      <Card id="award-scenario" className="scroll-mt-4 p-5"><h3 className="font-semibold">Award scenarios</h3><p className="mt-1 text-sm text-slate-600">Build a comparison snapshot above before creating an eligibility-checked proposal.</p></Card>
    </>}
    {data && snapshot && <>
      <Card className="space-y-3 p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div><p className="text-sm font-semibold">{data.rfx_title}</p><p className="text-xs text-slate-500">{data.lines.length} requested lines · {data.suppliers.length} suppliers · {data.base_currency} · {data.calculation_version}</p></div>
          <label className="flex items-center gap-2 text-xs"><input type="checkbox" checked={eligibleOnly} onChange={(event) => setEligibleOnly(event.target.checked)} /> Show qualification-eligible suppliers only</label>
        </div>
        <p className="rounded bg-amber-50 p-2 text-xs text-amber-950">{data.scope}</p>
        <p className="break-all text-[11px] text-slate-500">Snapshot {snapshot.snapshot_id} · fingerprint {snapshot.fingerprint}</p>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">{data.suppliers.map((supplier) => <div key={supplier.vendor_id} className="rounded border border-slate-200 p-3 text-xs">
          <p className="font-semibold">{supplier.vendor_name} <span className="font-normal text-slate-500">({supplier.vendor_code})</span></p>
          <p className="mt-1">Response: {supplier.response_status.replaceAll("_", " ")} · Qualification: {supplier.qualification_status.replaceAll("_", " ")}</p>
          <p>Ready lines {supplier.ready_line_count}/{supplier.total_line_count} · Award-eligible {supplier.eligible_line_count}/{supplier.total_line_count}</p>
          <p>Known partial amount: {amount(supplier.known_partial_amount, supplier.base_currency)}</p>
          <p className="font-medium">Complete estimated amount: {amount(supplier.complete_estimated_amount, supplier.base_currency)}</p>
          {!!supplier.delivery_coverage.length && <details className="mt-1"><summary className="cursor-pointer">Warehouse coverage</summary><ul className="mt-1 list-disc pl-4">{supplier.delivery_coverage.map((row) => <li key={row.location}>{row.location}: {row.outcome.replaceAll("_", " ")}{row.raw_source_value ? ` · “${row.raw_source_value}”` : ""}</li>)}</ul></details>}
          {supplier.revision_number !== null && <p>Supplier revision {supplier.revision_number}</p>}
          {supplier.message_id && <Link className="mt-1 inline-block font-semibold text-indigo-700 hover:underline" to={`/events/${eventId}/distribution/messages/${supplier.message_id}`}>Review response and source evidence</Link>}
        </div>)}</div>
      </Card>
      <Card className="overflow-hidden p-0">
        <div className="max-h-[70vh] overflow-auto">
          <table className="w-full min-w-[1000px] border-collapse text-left text-xs">
            <thead className="sticky top-0 z-10 bg-slate-100"><tr><th className="p-3">Buyer SKU / requested quantity</th>{visibleVendors.map((supplier) => <th key={supplier.vendor_id} className="p-3">{supplier.vendor_name}<span className="block font-normal text-slate-500">{supplier.qualification_status}</span></th>)}</tr></thead>
            <tbody className="divide-y divide-slate-100">{data.lines.map((line) => <tr key={line.rfx_line_id} className="align-top">
              <th scope="row" className="max-w-72 p-3 font-medium"><span className="block">{line.line_code}</span><span className="block font-normal text-slate-600">{line.description}</span><span className="block font-normal text-slate-500">{line.requested_quantity ?? "Quantity unknown"} {line.requested_uom}</span></th>
              {visibleVendors.map((supplier) => {
                const offer = line.offers.find((item) => item.vendor_id === supplier.vendor_id);
                if (!offer) return <td key={supplier.vendor_id} className="p-3">—</td>;
                return <td key={supplier.vendor_id} className="min-w-48 p-3">
                  <span className={`inline-block rounded px-2 py-1 font-semibold ${offer.status === "ready" ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-900"}`}>{offer.status.replaceAll("_", " ")}</span>
                  <p className="mt-1">Raw: {offer.raw_amounts.join(" / ") || "unknown"}</p>
                  {offer.gross_normalized_unit_rate !== null && offer.line_discount_percent_applied !== null && <p>Gross unit rate {amount(offer.gross_normalized_unit_rate, offer.base_currency)} · accepted line discount {offer.line_discount_percent_applied}% ({amount(offer.line_discount_amount_per_unit, offer.base_currency)} per unit)</p>}
                  {offer.minimum_order_quantity_status !== "not_required" && <p>MOQ {offer.minimum_order_quantity ?? "unresolved"} · {offer.minimum_order_quantity_status.replaceAll("_", " ")}</p>}
                  <p>Normalized unit rate: {amount(offer.normalized_unit_rate, offer.base_currency)}</p>
                  {offer.pre_tax_landed_unit_rate !== null && <p>Pre-tax rate including reviewed line freight: {amount(offer.pre_tax_landed_unit_rate, offer.base_currency)} per unit · freight {amount(offer.freight_normalized_amount_per_unit, offer.base_currency)}</p>}
                  <p>Estimated at RFx quantity: {amount(offer.estimated_line_amount, offer.base_currency)}</p>
                  {offer.blockers.length > 0 && <details className="mt-1"><summary className="cursor-pointer text-rose-800">{offer.blockers.length} blocker(s)</summary><ul className="mt-1 list-disc pl-4 text-rose-800">{offer.blockers.map((item) => <li key={item}>{item}</li>)}</ul></details>}
                  {offer.excluded_terms.length > 0 && <details className="mt-1"><summary className="cursor-pointer text-amber-900">Excluded terms</summary><ul className="mt-1 list-disc pl-4">{offer.excluded_terms.map((item) => <li key={item}>{item}</li>)}</ul></details>}
                  {(offer.source_run_ids.length > 0 || offer.correction_ids.length > 0) && <details className="mt-1"><summary className="cursor-pointer text-indigo-700">Lineage references</summary><p className="mt-1 break-all">Source runs: {offer.source_run_ids.join(", ") || "none"}</p><p className="break-all">Corrections: {offer.correction_ids.join(", ") || "none"}</p></details>}
                  <p className={offer.eligible_for_award ? "mt-1 font-semibold text-emerald-800" : "mt-1 text-slate-500"}>{offer.eligible_for_award ? "Eligible for award scenario" : "Not award eligible"}</p>
                </td>;
              })}
            </tr>)}</tbody>
          </table>
        </div>
      </Card>
      <div id="analyst" className="scroll-mt-4"><ProcurementAnalyst eventId={eventId} versionId={versionId} snapshot={snapshot} /></div>
      <Card id="award-scenario" className="scroll-mt-4 space-y-4 p-5" aria-label="Award scenario">
        <div><h2 className="font-semibold">Award scenario proposal</h2><p className="mt-1 text-xs text-slate-600">Deterministic estimates use eligible normalized pre-tax material rates, including accepted line discounts. Per-unit freight is displayed separately but does not affect supplier selection yet; unresolved or unallocated freight, taxes and unsupported terms remain excluded. Incomplete scenarios cannot be approved.</p></div>
        <div className="flex flex-wrap gap-2"><select className="rounded-md border px-3 py-2 text-sm" value={strategy} onChange={(event) => setStrategy(event.target.value as typeof strategy)} aria-label="Award strategy"><option value="single_supplier">Single eligible supplier</option><option value="lowest_eligible_per_line">Lowest eligible supplier per line</option><option value="lowest_eligible_per_location">Lowest eligible supplier per SKU and warehouse</option></select><Button size="sm" variant="outline" disabled={scenarioBusy} onClick={() => void createScenario()}>{scenarioBusy ? "Building…" : "Build proposal"}</Button></div>
        {scenario && <div className="space-y-3 rounded-lg border border-slate-200 p-4"><div className="flex flex-wrap justify-between gap-2"><p className="text-sm font-semibold">{scenario.strategy.replaceAll("_", " ")} · {scenario.completeness} · {scenario.approval_status}</p><div className="flex items-center gap-3"><p className="text-sm font-semibold">{amount(scenario.total_cost, scenario.currency)}</p><a className="inline-flex items-center gap-1 text-xs font-medium text-indigo-700 hover:underline" href={distributionApi.awardScenarioExportUrl(eventId, versionId, snapshot.snapshot_id, scenario.id)}><Download size={13} /> Export proposal CSV</a></div></div>
          <p className="break-all text-[11px] text-slate-500">Proposal {scenario.id} · calculation {scenario.calculation_version} · comparison {scenario.snapshot_id}</p>
          {scenario.blockers.length > 0 && <ul className="list-disc pl-5 text-xs text-rose-800">{scenario.blockers.map((item) => <li key={item}>{item}</li>)}</ul>}
          {scenario.excluded_terms.length > 0 && <p className="text-xs text-amber-900">Excluded: {scenario.excluded_terms.join("; ")}</p>}
          {scenario.excluded_offers.length > 0 && <details className="rounded border border-amber-200 bg-amber-50 p-2 text-xs"><summary className="cursor-pointer font-medium text-amber-950">Excluded suppliers and locations ({scenario.excluded_offers.length})</summary><ul className="mt-2 space-y-1">{scenario.excluded_offers.map((item, index) => <li key={`${item.line_code}-${item.vendor_id}-${item.delivery_location ?? "all"}-${index}`}><span className="font-medium">{item.line_code} · {item.vendor_code}{item.delivery_location ? ` · ${item.delivery_location}` : ""}</span> — {item.reasons.join("; ")}</li>)}</ul></details>}
          {!!scenario.allocations.length && <div className="overflow-auto"><table className="w-full text-left text-xs"><thead><tr><th className="p-2">SKU</th><th className="p-2">Supplier</th><th className="p-2">Qty</th><th className="p-2">Warehouse split</th><th className="p-2">Unit rate</th><th className="p-2">Estimated cost</th></tr></thead><tbody>{scenario.allocations.map((row, index) => <tr key={`${row.rfx_line_id}-${row.delivery_location ?? "all-sites"}-${index}`} className="border-t"><td className="p-2">{row.line_code}</td><td className="p-2">{row.vendor_code}</td><td className="p-2">{row.quantity}</td><td className="p-2">{row.site_quantities.length ? <ul>{row.site_quantities.map((site) => <li key={site.location}>{site.location}: {site.quantity} ({site.percentage}%) · supplier coverage {site.supplier_coverage.replaceAll("_", " ")}</li>)}</ul> : row.delivery_location ?? "Not specified"}</td><td className="p-2">{amount(row.unit_rate, scenario.currency)}</td><td className="p-2">{amount(row.estimated_cost, scenario.currency)}</td></tr>)}</tbody></table></div>}
          {scenario.completeness === "complete" && scenario.approval_status === "proposed" && <div className="flex flex-wrap gap-2"><input className="min-w-56 flex-1 rounded-md border px-3 py-2 text-sm" value={approvalReason} maxLength={1000} onChange={(event) => setApprovalReason(event.target.value)} placeholder="Approval reason (required)" aria-label="Approval reason" /><Button size="sm" disabled={scenarioBusy || approvalReason.trim().length < 10} onClick={() => void (async () => { setScenarioBusy(true); try { setScenario(await distributionApi.approveAwardScenario(eventId, versionId, snapshot.snapshot_id, scenario.id, approvalReason.trim())); } catch (issue) { setError(issue instanceof Error ? issue.message : "Approval failed."); } finally { setScenarioBusy(false); } })()}>Approve proposal</Button></div>}
          {scenario.approval_status === "approved" && <p className="text-xs text-emerald-800">Proposal approval recorded. This does not execute a supplier award.</p>}
        </div>}
      </Card>
    </>}
  </div>;
}
