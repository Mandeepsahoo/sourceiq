import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { MailBadge, MailNotice, statusLabel, timeLabel } from "@/components/supplier-mailbox";
import { SkuMappingReview } from "@/components/sku-mapping-review";
import { QualificationReview } from "@/components/qualification-review";
import { CommercialTermReview } from "@/components/commercial-term-review";
import { DeliveryCoverageReview } from "@/components/delivery-coverage-review";
import { distributionApi, type ExtractionActivity, type ExtractionSource, type QuotationFact } from "@/lib/distribution-api";

const isActive = (status?: string) => status === "queued" || status === "processing";
const errorText = (reason: unknown) => reason instanceof Error ? reason.message : "Could not load document extraction.";

export function ResponseExtraction({ eventId, submissionId, messageId }: { eventId: string; submissionId: string; messageId: string }) {
  const [activity, setActivity] = useState<ExtractionActivity>();
  const [error, setError] = useState("");
  const [posting, setPosting] = useState(false);
  const active = isActive(activity?.status);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const current = await distributionApi.extraction(eventId, submissionId);
        if (!cancelled) { setActivity(current); setError(""); }
      } catch (reason) {
        if (!cancelled) setError(errorText(reason));
      }
    }
    void load();
    const timer = active ? window.setInterval(() => void load(), 1500) : undefined;
    return () => { cancelled = true; window.clearInterval(timer); };
  }, [eventId, submissionId, active]);

  async function process(source?: ExtractionSource) {
    setError("");
    setPosting(true);
    try {
      await distributionApi.startExtraction(eventId, submissionId, source?.id, source?.history[0]?.id);
      setActivity(await distributionApi.extraction(eventId, submissionId));
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setPosting(false);
    }
  }

  return <Card aria-label="Document extraction" className="space-y-4 p-5">
    <header className="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h2 className="font-semibold">Document intelligence</h2>
        <p className="mt-1 text-sm text-slate-600">Processing sends supported source content to the configured OpenAI model.</p>
      </div>
      {activity?.sources.some((source) => source.supported && source.status === "received") &&
        <Button size="sm" disabled={posting || active} onClick={() => void process()}>Process response</Button>}
    </header>
    {error && <MailNotice error text={error} />}
    {!activity && !error && <p role="status" className="text-sm text-slate-600">Loading extraction activity…</p>}
    {activity && <p role="status" className="text-sm text-slate-600">{statusLabel(activity.status)}{posting && " · Submitting…"}</p>}
    {!!activity?.cross_document_variances.length && <section className="rounded-lg border border-amber-300 bg-amber-50 p-3" aria-label="Cross-document review">
      <h3 className="text-sm font-semibold text-amber-950">Cross-document differences · buyer review required</h3>
      <ul className="mt-2 space-y-2 text-xs text-amber-950">{activity.cross_document_variances.map((row, index) => <li key={`${row.field}-${index}`}>
        <p className="font-semibold">{row.field}</p><p>{row.message}</p>
        <ul className="mt-1 space-y-0.5">{row.observations.map((observation, item) => <li key={`${observation.source_id}-${item}`}>{observation.source_name}: {observation.value}</li>)}</ul>
      </li>)}</ul>
    </section>}
    {activity?.sources.map((source) => <section key={source.id} className="space-y-3 rounded-lg border border-slate-200 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <h3 className="break-words text-sm font-semibold">{source.name}</h3>
          <p className="mt-1 text-xs text-slate-600">{source.physical_format.replaceAll("_", " ")} · {source.role.replaceAll("_", " ")} · {statusLabel(source.status)}</p>
        </div>
        {source.supported && <Button size="sm" variant="outline" disabled={posting || isActive(source.status)} onClick={() => void process(source)}>
          {source.status === "failed" ? "Retry extraction" : source.history.length && !isActive(source.status) ? "Reprocess document" : "Process document"}
        </Button>}
      </div>
      {!source.supported && <p className="text-sm text-slate-600">Extraction for this format is unavailable. The original is available above.</p>}
      {source.physical_format === "xlsx" && <a href={distributionApi.documentUrl(eventId, messageId, source.id)}
        download={source.name} className="inline-block text-xs font-semibold text-indigo-700 hover:underline">Open original workbook</a>}
      {source.physical_format === "pdf" && <a href={distributionApi.documentUrl(eventId, messageId, source.id)}
        download={source.name} className="inline-block text-xs font-semibold text-indigo-700 hover:underline">Download original PDF</a>}
      {source.physical_format === "docx" && <a href={distributionApi.documentUrl(eventId, messageId, source.id)}
        download={source.name} className="inline-block text-xs font-semibold text-indigo-700 hover:underline">Download original Word document</a>}
      {(source.physical_format === "jpeg" || source.physical_format === "png") && <a href={distributionApi.documentUrl(eventId, messageId, source.id)}
        target="_blank" rel="noopener noreferrer" className="inline-block text-xs font-semibold text-indigo-700 hover:underline">Open original image</a>}
      {source.status === "processing" && !!source.history[0]?.total_batches && <p role="status" className="text-xs text-slate-700">
        {source.history[0].completed_batches ?? 0} of {source.history[0].total_batches} {source.physical_format === "pdf" ? "PDF page groups" : source.physical_format === "docx" ? "Word table and paragraph groups" : "workbook row groups"} processed
      </p>}
      {source.history[0]?.diagnostic && <p className="text-sm text-rose-700">{source.history[0].diagnostic}</p>}
      {source.preview && <SourcePreview key={source.preview.run_id} source={source}
        eventId={eventId} submissionId={submissionId}
        pageUrl={(page) => distributionApi.documentPageUrl(eventId, messageId, source.id, page)}
        originalUrl={distributionApi.documentUrl(eventId, messageId, source.id)} />}
      {!!source.history.length && <details className="text-xs text-slate-600">
        <summary className="cursor-pointer font-semibold">Extraction activity</summary>
        <ul className="mt-2 space-y-2">{source.history.map((run) => <li key={run.id} className="break-words">
          {statusLabel(run.status)} · {timeLabel(run.completed_at || run.queued_at)} · {run.model ?? "Model not configured"}<br />
          Schema {run.schema_version} · Parser {run.parser_version} · Prompt {run.prompt_version} · Run {run.id}
        </li>)}</ul>
      </details>}
    </section>)}
  </Card>;
}

function SourcePreview({ source, eventId, submissionId, pageUrl, originalUrl }: { source: ExtractionSource; eventId: string; submissionId: string; pageUrl: (page: number) => string; originalUrl: string }) {
  const preview = source.preview!;
  const [page, setPage] = useState(1);
  const groups = new Map<string, typeof preview.evidence>();
  for (const row of preview.evidence) {
    const rows = groups.get(row.field_path) ?? [];
    rows.push(row);
    groups.set(row.field_path, rows);
  }
  const isWorkbook = source.physical_format === "xlsx";
  const isPdf = source.physical_format === "pdf";
  const isImage = source.physical_format === "jpeg" || source.physical_format === "png";
  const isQuotation = isWorkbook || isPdf || source.physical_format === "docx" || source.physical_format === "jpeg" || source.physical_format === "png";
  const [zoom, setZoom] = useState(100);
  const reported = (fact: QuotationFact | null) => fact?.raw_value ?? (fact ? statusLabel(fact.status) : "Not stated");
  function showEvidence(path: string, rows: typeof preview.evidence) {
    return <div key={path} className="break-words rounded bg-slate-50 p-2 text-xs">
      <p className="font-semibold text-slate-800">{path.replaceAll("_", " ").replaceAll(".", " · ")}</p>
      {rows[0].original_value !== null && <p className="mt-0.5 whitespace-pre-wrap text-slate-800">{rows[0].original_value}</p>}
      {rows.map((row, index) => {
        const location = row.location?.worksheet ? `${row.location.worksheet}!${row.location.cells}` : row.location?.pdf_page ? `PDF page ${row.location.pdf_page}${row.location.table ? ` · ${row.location.table}` : ""}` : row.location?.table ? `${row.location.table}${row.location.heading_text ? ` · ${row.location.heading_text}` : ""}` : row.location?.paragraph ? `Paragraph ${row.location.paragraph}${row.location.heading_text ? ` · ${row.location.heading_text}` : ""}` : row.location?.text_line ? `Line ${row.location.text_line}` : "";
        return <div key={index} className="mt-1 whitespace-pre-wrap text-slate-600">
          {row.validation_status === "checked" ? <>
            {location && `${location} · `}{row.source_excerpt}
            {row.location?.pdf_page && <button type="button" className="ml-2 font-semibold text-indigo-700 hover:underline" onClick={() => setPage(row.location!.pdf_page!)}>View source page</button>}
            {row.location?.pdf_bbox && <p>Source bounds {row.location.pdf_bbox.join(", ")} · {row.extraction_method ?? "PDF text"}</p>}
            {row.location?.worksheet && <p>Original cell value {row.original_cell_value ?? "Unavailable"}{row.cached_value !== null && row.cached_value !== undefined && ` · Cached result ${row.cached_value}`}
              {row.location.source_range && row.location.source_range !== row.location.cells && ` · Source range ${row.location.source_range}`}
              {row.number_format && row.number_format !== "General" && ` · Format ${row.number_format}`}</p>}
          </> : <>Review required · Source reference could not be verified{row.location?.pdf_page && <button type="button" className="ml-2 text-indigo-700 hover:underline" onClick={() => setPage(row.location!.pdf_page!)}>View page {row.location.pdf_page}</button>}{row.location?.image_region && ` · Image region ${row.location.image_region.join(", ")}`}</>}
        </div>;
      })}
    </div>;
  }
  return <div className="space-y-3">
    {isPdf && <div className="space-y-2 rounded border border-slate-200 p-2">
      <p className="text-xs font-semibold">Original PDF preview · page {page}</p>
      <div className="flex flex-wrap gap-2">{(preview.pdf_pages ?? []).map((item) => <button key={item.page} type="button"
        onClick={() => setPage(item.page)} className={`rounded px-2 py-1 text-xs ${page === item.page ? "bg-indigo-100 text-indigo-900" : "bg-slate-100 text-slate-700"}`}>
        Page {item.page} · {item.status.replaceAll("_", " ")}</button>)}</div>
      <a href={pageUrl(page)} target="_blank" rel="noopener noreferrer" className="block text-xs font-semibold text-indigo-700 hover:underline">Open page {page} in a new tab</a>
      <img alt={`Rendered original PDF page ${page}`} src={pageUrl(page)} className="max-h-[32rem] w-full rounded border border-slate-200 object-contain" />
    </div>}
    {isImage && <div className="space-y-2 rounded border border-slate-200 p-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs font-semibold">Original rate-card image · visual text is review required</p>
        <label className="flex items-center gap-2 text-xs">Zoom {zoom}%
          <input aria-label="Image zoom" type="range" min="100" max="400" step="25" value={zoom} onChange={(event) => setZoom(Number(event.target.value))} />
        </label>
      </div>
      {!!preview.image_metadata?.[0] && <p className="text-xs text-slate-600">{preview.image_metadata[0].width} × {preview.image_metadata[0].height} px · EXIF orientation {preview.image_metadata[0].exif_orientation} · {preview.image_metadata[0].preprocessing}</p>}
      <div className="max-h-[32rem] overflow-auto rounded border border-slate-200" aria-label="Scrollable original rate-card image">
        <img alt={`Original supplier rate card ${source.name}`} src={originalUrl} style={{ width: `${zoom}%`, maxWidth: "none" }} />
      </div>
    </div>}
    {preview.extraction && <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        <MailBadge color="indigo">AI extracted</MailBadge>
        {preview.evidence.some((row) => row.validation_status === "checked") && <MailBadge color="green">Evidence checked</MailBadge>}
        <MailBadge color="amber">Buyer verification pending</MailBadge>
      </div>
      <p className="text-xs text-slate-600">{preview.extraction.business_purposes.map(statusLabel).join(" · ") || "Unknown document purpose"}</p>
      {preview.run_id !== source.history[0]?.id && <p className="text-xs text-slate-600">Showing the most recent result with extracted data.</p>}
      {!!preview.extraction.group_pricing_observations.length && <div className="rounded border border-indigo-100 bg-indigo-50 p-3 text-xs">
        <p className="font-semibold">Group-level pricing · not mapped to individual SKUs</p>
        <ul className="mt-1 space-y-1">{preview.extraction.group_pricing_observations.map((rule, index) => <li key={index}>
          {[rule.product_group?.raw_value, rule.quoted_price?.raw_value, rule.original_currency?.raw_value, rule.pricing_unit?.raw_value].filter(Boolean).join(" · ") || "Unresolved group pricing"}
        </li>)}</ul>
      </div>}
      {!!preview.extraction.questionnaire_answers.length && <div className="rounded border border-slate-200 p-3 text-xs">
        <p className="font-semibold">Supplier questionnaire observations · buyer verification required</p>
        <ul className="mt-1 space-y-1">{preview.extraction.questionnaire_answers.map((answer, index) => <li key={index}>
          {answer.candidate_buyer_question_code ? `Candidate ${answer.candidate_buyer_question_code}` : "No buyer question mapped"} · {answer.mapping_status.replaceAll("_", " ")} · {answer.answer_status.replaceAll("_", " ")}
        </li>)}</ul>
      </div>}
      {!!preview.extraction.historical_references.length && <div className="rounded border border-amber-200 bg-amber-50 p-3 text-xs">
        <p className="font-semibold">Historical references · no values carried forward</p>
        <ul className="mt-1 space-y-1">{preview.extraction.historical_references.map((reference, index) => <li key={index}>
          {reference.reference_wording?.raw_value ?? reference.reference_type.replaceAll("_", " ")} · {reference.resolution_status.replaceAll("_", " ")}
        </li>)}</ul>
      </div>}
      {!!preview.extraction.amendment_observations.length && <div className="rounded border border-amber-200 bg-amber-50 p-3 text-xs">
        <p className="font-semibold">Amendments · precedence is not inferred from processing order</p>
        <ul className="mt-1 space-y-1">{preview.extraction.amendment_observations.map((amendment, index) => <li key={index}>
          {amendment.amended_field?.raw_value ?? "Commercial field"} · {amendment.replacement_value?.raw_value ?? "Replacement not stated"} · {amendment.precedence.replaceAll("_", " ")}
        </li>)}</ul>
      </div>}
      {!!preview.extraction.supporting_document_facts.length && <p className="text-xs text-slate-600">
        {preview.extraction.supporting_document_facts.length} supporting-document observation(s). Claims are not independently authenticated.
      </p>}
    </div>}
    {isQuotation && preview.extraction && <>
      <div className="overflow-x-auto rounded-lg border border-slate-200">
        <table aria-label="Extracted quotation lines" className="w-full text-left text-xs text-slate-700">
          <thead className="border-b bg-slate-50"><tr>{["Item", "Raw price", "Currency", "Price basis", "Offered qty", "MOQ", "Lead time"].map((heading) =>
            <th key={heading} scope="col" className="px-3 py-2 font-semibold">{heading}</th>)}</tr></thead>
          <tbody className="divide-y divide-slate-100">{preview.extraction.lines.map((line, index) => {
            const priceChecked = groups.get(`lines.${index}.quoted_price`)?.some((row) => row.validation_status === "checked");
            const evidence = [...groups].filter(([path]) => path.startsWith(`lines.${index}.`));
            return <tr key={index} className="align-top">
              <td className="min-w-44 space-y-1 px-3 py-2"><p className="font-semibold">{line.supplier_item_code?.raw_value || line.referenced_buyer_sku?.raw_value || `Line ${index + 1}`}</p>
                <p>{reported(line.raw_description)}</p><details><summary className="cursor-pointer text-indigo-700">Source evidence</summary>
                  <div className="mt-2 space-y-1">{evidence.map(([path, rows]) => showEvidence(path, rows))}</div></details>
              </td>
              <td className="px-3 py-2"><p>{reported(line.quoted_price)}</p>{line.quoted_price?.raw_value && !priceChecked && <p className="text-amber-800">Review required</p>}</td>
              <td className="px-3 py-2">{reported(line.original_currency)}</td>
              <td className="px-3 py-2">{[line.pricing_basis_quantity?.raw_value, line.pricing_basis_unit?.raw_value ?? line.original_pricing_unit?.raw_value].filter(Boolean).join(" ") || "Not stated"}</td>
              <td className="px-3 py-2">{reported(line.offered_quantity)}</td>
              <td className="px-3 py-2">{reported(line.minimum_order_quantity)}</td>
              <td className="px-3 py-2">{reported(line.lead_time)}</td>
            </tr>;
          })}</tbody>
        </table>
      </div>
      <SkuMappingReview eventId={eventId} submissionId={submissionId} sourceRunId={preview.run_id} />
    </>}
    {preview.extraction && (preview.extraction.questionnaire_answers.length > 0 || preview.extraction.business_purposes.includes("questionnaire_response")) &&
      <QualificationReview eventId={eventId} submissionId={submissionId} sourceRunId={preview.run_id} />}
    {preview.extraction && (preview.extraction.commercial_terms || preview.extraction.discounts.length > 0 || preview.extraction.lines.some((line) => line.item_discount || line.conditions || line.freight || line.taxes)) &&
      <CommercialTermReview eventId={eventId} submissionId={submissionId} sourceRunId={preview.run_id} />}
    {preview.extraction && <DeliveryCoverageReview eventId={eventId} submissionId={submissionId} sourceRunId={preview.run_id} />}
    {[...groups].filter(([path]) => !isQuotation || !path.startsWith("lines.")).map(([path, rows]) => showEvidence(path, rows))}
    {!!preview.issues.length && <div className="rounded-lg bg-amber-50 p-3 text-xs text-amber-950">
      <p className="font-semibold">Review required</p>
      <ul className="mt-1 list-disc space-y-1 pl-4">{preview.issues.map((issue, index) => <li key={index}>{issue.field_path && `${issue.field_path.replaceAll("_", " ")} · `}{issue.message}</li>)}</ul>
    </div>}
  </div>;
}
