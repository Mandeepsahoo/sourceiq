import { ArrowLeft, ArrowRight, Download, FileText, Inbox, Paperclip } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ResponseExtraction } from "@/components/response-extraction";
import { fieldClass, MailBadge, MailNotice, messageUrl, MessageTable, statusLabel, timeLabel } from "@/components/supplier-mailbox";
import { distributionApi, type Supplier, type SupplierMessage, type SupplierMessageDetail, type VersionList } from "@/lib/distribution-api";
import { cn } from "@/lib/cn";

const PAGE_SIZE = 30;

export function SupplierInboxPage() {
  const navigate = useNavigate();
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<{ messages: SupplierMessage[]; total: number }>();
  const [error, setError] = useState("");
  const [opening, setOpening] = useState(false);
  useEffect(() => {
    let active = true;
    setPage(undefined); setError("");
    distributionApi.inbox(offset, PAGE_SIZE).then((data) => { if (active) setPage(data); })
      .catch((reason: Error) => { if (active) setError(reason.message); });
    return () => { active = false; };
  }, [offset]);

  async function openDemo() {
    setOpening(true); setError("");
    try {
      const demo = await distributionApi.openDemo();
      navigate(`/events/${demo.event_id}`);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "The seeded demo could not be opened."); }
    finally { setOpening(false); }
  }

  return <div className="space-y-5">
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div><h1 className="text-2xl font-bold tracking-tight text-slate-900">Supplier responses</h1><p className="mt-1 text-sm text-slate-500">Incoming messages and original documents across sourcing events.</p></div>
      <Button variant="outline" onClick={() => void openDemo()} disabled={opening}><Inbox size={16} /> Open seeded demo draft</Button>
    </div>
    {error && <MailNotice text={error} error />}
    {page ? <>
      <MessageTable messages={page.messages} empty="No supplier responses yet. The seeded demo opens as a draft: set and save a response deadline in Scope, then review and publish it. Next choose Distribute RFx, preview and confirm simulated invitations, and select Simulate all five responses." />
      {page.total > 0 && <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-slate-600">
        <span>{offset + 1}–{Math.min(offset + PAGE_SIZE, page.total)} of {page.total} responses</span>
        <div className="flex gap-2"><Button size="sm" variant="outline" disabled={!offset} onClick={() => setOffset(offset - PAGE_SIZE)}>Previous</Button><Button size="sm" variant="outline" disabled={offset + PAGE_SIZE >= page.total} onClick={() => setOffset(offset + PAGE_SIZE)}>Next</Button></div>
      </div>}
    </> : !error && <Card className="p-6 text-sm text-slate-500">Loading supplier responses…</Card>}
  </div>;
}

function useIntakeTarget(eventId: string, preferredVersion: string | null) {
  const [versions, setVersions] = useState<VersionList>();
  const [vendors, setVendors] = useState<Supplier[]>([]);
  const [versionId, setVersion] = useState("");
  const [vendorId, setVendor] = useState("");
  const [predecessorId, setPredecessor] = useState("");
  const [responses, setResponses] = useState<SupplierMessage[]>([]);
  const [error, setError] = useState("");
  const [loadedVersion, setLoadedVersion] = useState("");

  useEffect(() => {
    let active = true;
    Promise.all([distributionApi.versions(eventId), distributionApi.vendors()]).then(([list, allVendors]) => {
      if (!active) return;
      setVersions(list); setVendors(allVendors);
      setVersion(list.versions.find((version) => version.id === preferredVersion)?.id ?? list.versions[0]?.id ?? "");
    }).catch((reason: Error) => { if (active) setError(reason.message); });
    return () => { active = false; };
  }, [eventId, preferredVersion]);

  useEffect(() => {
    if (!versionId) return;
    let active = true;
    setError("");
    distributionApi.workspace(eventId, versionId).then((workspace) => {
      if (active) { setResponses(workspace.messages); setLoadedVersion(versionId); }
    }).catch((reason: Error) => { if (active) setError(reason.message); });
    return () => { active = false; };
  }, [eventId, versionId]);

  const latest = responses.filter((response) => response.vendor_id === vendorId && response.submission_id && response.version_id === versionId)
    .reduce<SupplierMessage | undefined>((current, response) => (response.revision_number ?? 0) > (current?.revision_number ?? 0) ? response : current, undefined);
  return {
    versions, vendors, versionId, vendorId, predecessorId, latest, error,
    ready: !!versionId && loadedVersion === versionId && (!latest || !!predecessorId),
    changeVersion: (value: string) => { setVersion(value); setLoadedVersion(""); setPredecessor(""); },
    changeVendor: (value: string) => { setVendor(value); setPredecessor(""); },
    setPredecessor,
  };
}

function TargetFields({ target, requireVendor = false, disabled = false }: { target: ReturnType<typeof useIntakeTarget>; requireVendor?: boolean; disabled?: boolean }) {
  return <fieldset disabled={disabled} className="grid gap-3 sm:grid-cols-2">
    <label className="text-sm font-semibold text-slate-700">Published RFx version
      <select className={cn(fieldClass, "mt-1")} value={target.versionId} onChange={(event) => target.changeVersion(event.target.value)} required>
        <option value="" disabled>Select an issued version</option>
        {target.versions?.versions.map((version) => <option key={version.id} value={version.id}>v{version.version_number} · {version.title}</option>)}
      </select>
    </label>
    <label className="text-sm font-semibold text-slate-700">Supplier
      <select aria-label="Supplier" className={cn(fieldClass, "mt-1")} value={target.vendorId} onChange={(event) => target.changeVendor(event.target.value)} required={requireVendor}>
        <option value="">{requireVendor ? "Choose a supplier" : "Unmatched · associate later"}</option>
        {target.vendors.map((vendor) => <option key={vendor.id} value={vendor.id}>{vendor.display_name} ({vendor.vendor_code})</option>)}
      </select>
    </label>
    {target.latest && <label className="text-sm font-semibold text-slate-700 sm:col-span-2">Previous quotation
      <select aria-label="Previous quotation" className={cn(fieldClass, "mt-1")} required value={target.predecessorId} onChange={(event) => target.setPredecessor(event.target.value)}>
        <option value="">Confirm this is a revised quotation</option>
        <option value={target.latest.submission_id ?? ""}>Revise quotation #{target.latest.revision_number} · {target.latest.subject}</option>
      </select>
    </label>}
  </fieldset>;
}

export function SupplierUploadPage() {
  const { eventId = "" } = useParams();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const target = useIntakeTarget(eventId, params.get("version"));
  const requestId = useRef("");
  const fileInput = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!target.ready || working) return;
    const form = new FormData(event.currentTarget);
    if (!requestId.current) requestId.current = crypto.randomUUID();
    form.set("request_id", requestId.current);
    if (target.vendorId) form.set("vendor_id", target.vendorId);
    if (target.predecessorId) form.set("predecessor_id", target.predecessorId);
    files.forEach((file) => form.append("files", file));
    setWorking(true); setError("");
    try {
      const result = await distributionApi.receive(eventId, target.versionId, form);
      navigate(messageUrl(eventId, result.message_id), { state: { duplicate: result.duplicate } });
    } catch (reason) { setError(reason instanceof Error ? reason.message : "The response could not be saved. Retry the same submission."); }
    finally { setWorking(false); }
  }

  return <div className="mx-auto max-w-3xl space-y-5">
    <Link to={`/events/${eventId}/distribution?tab=inbox&version=${target.versionId}`} className="inline-flex items-center gap-2 text-sm font-semibold text-indigo-700"><ArrowLeft size={15} /> RFx responses</Link>
    <div><h1 className="text-2xl font-bold tracking-tight text-slate-900">Record supplier response</h1><p className="mt-1 text-sm text-slate-500">Paste the original email body, upload original documents, or do both.</p></div>
    {(error || target.error) && <MailNotice text={error || target.error} error />}
    <Card className="p-5 sm:p-6"><form onSubmit={(event) => void submit(event)} className="space-y-4">
      <TargetFields target={target} disabled={working} />
      <fieldset disabled={working} className="space-y-4">
        <label className="block text-sm font-semibold text-slate-700">Sender<input name="sender" maxLength={320} className={cn(fieldClass, "mt-1")} placeholder="Supplier name or email address" /></label>
        <label className="block text-sm font-semibold text-slate-700">Subject<input name="subject" maxLength={300} className={cn(fieldClass, "mt-1")} placeholder="Optional when supplied by an EML file" /></label>
        <label className="block text-sm font-semibold text-slate-700">Original email body<textarea name="body" maxLength={200000} rows={7} className={cn(fieldClass, "mt-1")} /></label>
        <label className="block rounded-lg border border-dashed border-slate-300 bg-slate-50 p-4 text-sm font-semibold text-slate-700">
          <span className="flex items-center gap-2"><Paperclip size={16} /> Original attachments</span>
          <input ref={fileInput} type="file" aria-label="Original attachments" multiple accept=".xlsx,.csv,.pdf,.docx,.jpg,.jpeg,.png,.txt,.eml" className="mt-2 block w-full text-xs" onChange={(event) => setFiles(Array.from(event.target.files ?? []))} />
          <span className="mt-2 block text-xs font-normal text-slate-500">XLSX, PDF, DOCX, JPG, PNG, TXT or EML. Up to 10 files, 10 MB each and 30 MB total.</span>
        </label>
        {files.length > 0 && <Button type="button" variant="outline" size="sm" onClick={() => {
          if (fileInput.current) fileInput.current.value = "";
          setFiles([]);
          setError("");
        }}>Clear files</Button>}
      </fieldset>
      <Button type="submit" disabled={!target.ready || working}>{working ? "Saving original response…" : "Save supplier response"}<ArrowRight size={15} /></Button>
    </form></Card>
  </div>;
}

export function SupplierMessagePage() {
  const { eventId = "", messageId = "" } = useParams();
  const route = useLocation();
  const [message, setMessage] = useState<SupplierMessageDetail>();
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setError(""); setMessage(undefined);
    distributionApi.message(eventId, messageId).then((data) => { if (active) setMessage(data); })
      .catch((reason: Error) => { if (active) setError(reason.message); });
    return () => { active = false; };
  }, [eventId, messageId]);

  if (!message) return error ? <MailNotice text={error} error /> : <Card className="p-5 text-sm text-slate-500">Loading original message…</Card>;
  const inbox = message.direction === "inbound";
  return <div className="mx-auto max-w-4xl space-y-5">
    <Link to={`/events/${eventId}/distribution?version=${message.version_id}&tab=${inbox ? "inbox" : "outbox"}`} className="inline-flex items-center gap-2 text-sm font-semibold text-indigo-700"><ArrowLeft size={15} /> {inbox ? "RFx responses" : "Simulated outbox"}</Link>
    <div><div className="flex flex-wrap gap-2">{!message.submission_id && <MailBadge color="indigo">{statusLabel(message.processing_status)}</MailBadge>}{message.late && <MailBadge color="amber">Late</MailBadge>}{message.older_version && <MailBadge>Earlier RFx version</MailBadge>}</div>
      <h1 className="mt-2 break-words text-2xl font-bold tracking-tight text-slate-900">{message.subject}</h1>
      <p className="mt-1 text-sm text-slate-500">{message.vendor_name ?? "Unmatched response"} · RFx v{message.version_number}{message.revision_number && ` · Quote revision ${message.revision_number}`} · {timeLabel(message.created_at)}</p>
    </div>
    {error && <MailNotice text={error} error />}
    {route.state?.duplicate && <MailNotice text="This message was already recorded. The existing response is shown here." />}
    <Card className="space-y-3 p-5">
      <h2 className="font-semibold">{inbox ? "Original message" : "Simulated invitation"}</h2>
      <dl className="grid grid-cols-[5rem_1fr] gap-2 text-sm text-slate-600"><dt className="font-semibold">From</dt><dd className="break-words">{message.sender || "Unspecified"}</dd><dt className="font-semibold">To</dt><dd className="break-words">{message.recipient || "Unspecified"}</dd><dt className="font-semibold">ID</dt><dd className="break-all font-mono text-xs">{message.source_message_id ?? message.id}</dd></dl>
      {message.in_reply_to_id && <Link to={messageUrl(eventId, message.in_reply_to_id)} className="text-xs font-semibold text-indigo-700 hover:underline">View threaded invitation</Link>}
      {message.body ? <pre className="whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-4 font-sans text-sm text-slate-700">{message.body}</pre> : <p className="text-sm text-slate-500">No email body was supplied.</p>}
    </Card>
    <Card className="p-5">
      <h2 className="mb-3 font-semibold">{inbox ? "Original documents" : "Issued RFx package"} ({message.documents.length})</h2>
      {!message.documents.length && <p className="text-sm text-slate-500">Email-only response.</p>}
      <ul className="divide-y divide-slate-100">{message.documents.map((document) => <li key={document.id} className="flex flex-wrap items-center justify-between gap-3 py-2">
        <div className="min-w-0"><div className="flex flex-wrap items-center gap-2 break-all text-sm font-medium"><FileText size={14} className="shrink-0 text-slate-500" />{document.original_filename}{document.duplicate && <MailBadge color="amber">Repeated file</MailBadge>}</div><div className="mt-1 text-xs text-slate-500">{statusLabel(document.role)} · {Math.ceil(document.size_bytes / 1024)} KB</div></div>
        <a href={distributionApi.documentUrl(eventId, message.id, document.id)} download={document.original_filename}
          aria-label={`Download ${document.original_filename}`} className="inline-flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm font-semibold text-indigo-700 hover:bg-indigo-50">
          <Download size={14} /> Download original
        </a>
      </li>)}</ul>
    </Card>
    {inbox && !message.submission_id && <AssociateForm key={message.id} message={message} onSaved={() => distributionApi.message(eventId, messageId).then(setMessage)} />}
    {inbox && message.submission_id && <ResponseExtraction key={message.submission_id} eventId={eventId} submissionId={message.submission_id} messageId={message.id} />}
    {inbox && message.submission_id && <Card className="space-y-3 p-5"><h2 className="font-semibold">Quotation history</h2>
      <div className="flex flex-wrap gap-2">
        {message.intake_status && <MailBadge color="green">{`Intake ${statusLabel(message.intake_status).toLowerCase()}`}</MailBadge>}
        {message.quotation_validation_status && <MailBadge>{`Quotation validation ${message.quotation_validation_status}`}</MailBadge>}
        {message.supplier_qualification_status && <MailBadge>{`Qualification ${message.supplier_qualification_status}`}</MailBadge>}
      </div>
      <ul className="space-y-2 text-sm">{message.history.map((revision) => <li key={revision.id}>
        <Link to={messageUrl(eventId, revision.id)} className={revision.id === message.id ? "font-semibold text-slate-900" : "font-semibold text-indigo-700 hover:underline"}>Revision {revision.revision_number} · {revision.subject}</Link><span className="ml-2 text-xs text-slate-500">{timeLabel(revision.created_at)}</span>
      </li>)}</ul>
    </Card>}
    {message.audit_actions.length > 0 && <Card className="p-5"><h2 className="font-semibold">Audit trail</h2><ul className="mt-2 list-inside list-disc text-sm text-slate-600">{message.audit_actions.map((action, index) => <li key={`${action}-${index}`}>{statusLabel(action)}</li>)}</ul></Card>}
  </div>;
}

function AssociateForm({ message, onSaved }: { message: SupplierMessageDetail; onSaved: () => Promise<void> }) {
  const target = useIntakeTarget(message.event_id, message.version_id);
  const [error, setError] = useState("");
  const [working, setWorking] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!target.ready || !target.vendorId || working) return;
    setWorking(true); setError("");
    try {
      await distributionApi.associate(message.event_id, message.id, target.versionId, target.vendorId, target.predecessorId || undefined);
      await onSaved();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "The response could not be associated."); }
    finally { setWorking(false); }
  }

  return <Card className="space-y-3 p-5"><h2 className="font-semibold">Associate unmatched response</h2>
    {(error || target.error) && <MailNotice text={error || target.error} error />}
    <form className="space-y-3" onSubmit={(event) => void submit(event)}>
      <TargetFields target={target} requireVendor disabled={working} />
      <Button size="sm" type="submit" disabled={!target.ready || !target.vendorId || working}>Save association</Button>
    </form>
  </Card>;
}
