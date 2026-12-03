import { ArrowLeft, FileText, Inbox, Mail, MailPlus, Scale, Send, Users } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { fieldClass, MailBadge, MailNotice, messageUrl, MessageTable, statusLabel, timeLabel } from "@/components/supplier-mailbox";
import { distributionApi, type DistributionWorkspace, type Invitation, type Preview, type Supplier, type VersionList } from "@/lib/distribution-api";
import { cn } from "@/lib/cn";
import { ComparisonWorkspace } from "@/components/comparison-workspace";

const views = [
  { id: "invitations", title: "Invitations", icon: Users },
  { id: "outbox", title: "Outbox", icon: Send },
  { id: "inbox", title: "Responses", icon: Inbox },
  { id: "comparison", title: "Comparison", icon: Scale },
  { id: "snapshot", title: "Published RFx", icon: FileText },
] as const;

export function RfxDistributionPage() {
  const { eventId = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const [versions, setVersions] = useState<VersionList>();
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [workspace, setWorkspace] = useState<DistributionWorkspace>();
  const [selected, setSelected] = useState<string[]>([]);
  const [previews, setPreviews] = useState<Preview[]>([]);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [revisionReason, setRevisionReason] = useState("");
  const versionId = versions?.versions.find((version) => version.id === params.get("version"))?.id ?? versions?.versions[0]?.id;
  const activeView = views.find((view) => view.id === params.get("tab"))?.id ?? "invitations";

  useEffect(() => {
    let active = true;
    Promise.all([distributionApi.versions(eventId), distributionApi.vendors()]).then(([data, vendors]) => {
      if (active) { setVersions(data); setSuppliers(vendors); }
    }).catch((reason: Error) => { if (active) setError(reason.message); });
    return () => { active = false; };
  }, [eventId]);

  useEffect(() => {
    if (!versionId) return;
    let active = true;
    setError(""); setNotice(""); setWorkspace(undefined); setSelected([]); setPreviews([]); setRevisionReason("");
    distributionApi.workspace(eventId, versionId).then((data) => {
      if (active) setWorkspace(data);
    }).catch((reason: Error) => { if (active) setError(reason.message); });
    return () => { active = false; };
  }, [eventId, versionId]);

  function changeParam(key: string, value: string) {
    const next = new URLSearchParams(params);
    next.set(key, value);
    setParams(next);
  }

  async function run(task: () => Promise<void>) {
    setWorking(true); setError(""); setNotice("");
    try { await task(); } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The operation failed. Please retry.");
    } finally { setWorking(false); }
  }

  function simulate(vendorId?: string) {
    if (!versionId) return;
    void run(async () => {
      const replies = await distributionApi.simulate(eventId, versionId, vendorId);
      const received = replies.filter((reply) => !reply.duplicate).length;
      setWorkspace(await distributionApi.workspace(eventId, versionId));
      setNotice(`${received} new responses received. ${replies.length - received} duplicate messages kept as existing responses.`);
      changeParam("tab", "inbox");
      window.scrollTo(0, 0);
    });
  }

  function updateParticipation(invitation: Invitation, status: Invitation["participation"]) {
    if (!versionId) return;
    void run(async () => {
      await distributionApi.participation(eventId, versionId, invitation.id, status);
      setWorkspace(await distributionApi.workspace(eventId, versionId));
    });
  }

  function dispatchInvitations(vendorIds: string[]) {
    if (!versionId) return;
    void run(async () => {
      const result = await distributionApi.dispatch(eventId, versionId, vendorIds);
      setWorkspace(await distributionApi.workspace(eventId, versionId));
      setPreviews([]);
      setSelected([]);
      const failures = result.failures?.length ?? 0;
      setNotice(`${result.sent} simulated invitations recorded. ${result.already_sent} already in the outbox.${failures ? ` ${failures} failed. Retry them in Supplier tracking.` : ""}`);
    });
  }

  function beginRevision(event: FormEvent) {
    event.preventDefault();
    if (!versionId) return;
    void run(async () => {
      await distributionApi.beginRevision(eventId, versionId, revisionReason);
      navigate(`/events/${eventId}`);
    });
  }

  if (!workspace || !versions || !versionId) return (
    <div className="space-y-4">
      <Link to={`/events/${eventId}`} className="inline-flex items-center gap-2 text-sm font-semibold text-indigo-700"><ArrowLeft size={15} /> RFx editor</Link>
      {error ? <MailNotice text={error} error /> : <Card className="p-6 text-sm text-slate-600">{versions?.versions.length === 0 ? "Review and publish the RFx before inviting suppliers or recording replies." : "Loading RFx distribution…"}</Card>}
    </div>
  );

  const requirements = workspace.requirements;
  const canDispatch = !workspace.supplier_release_issue && requirements.status === "published" && !!requirements.response_deadline && new Date(requirements.response_deadline).getTime() > Date.now();
  const invited = new Set(workspace.invitations.map((invitation) => invitation.vendor_id));
  const selectable = suppliers.filter((supplier) => supplier.active && !invited.has(supplier.id));
  const location = `/events/${eventId}/distribution`;

  return (
    <div className="space-y-6">
      <Link to={`/events/${eventId}`} className="inline-flex items-center gap-2 text-sm font-semibold text-indigo-700"><ArrowLeft size={15} /> RFx editor</Link>
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">RFx distribution</h1>
          <p className="mt-1 text-sm text-slate-600">{requirements.title}</p>
          <div className="mt-2 flex flex-wrap items-center gap-2"><MailBadge color="green">{statusLabel(requirements.status)}</MailBadge><span className="text-xs text-slate-500">Response deadline {timeLabel(requirements.response_deadline)}</span></div>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <label className="block text-xs font-semibold text-slate-600">RFx version
            <select className={cn(fieldClass, "mt-1 min-w-40")} value={versionId} disabled={working} onChange={(event) => changeParam("version", event.target.value)}>
              {versions.versions.map((version) => <option key={version.id} value={version.id}>v{version.version_number} · {statusLabel(version.status)}</option>)}
            </select>
          </label>
          <Link to={`${location}/upload?version=${versionId}`} className="inline-flex h-10 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-semibold text-white"><MailPlus size={16} /> Record response</Link>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[["Invited suppliers", workspace.invitations.length], ["Incoming responses", workspace.received_count], ["Unmatched responses", workspace.unmatched_count], ["Late responses", workspace.late_count]].map(([label, value]) => (
          <Card key={label} className="px-4 py-3"><div className="text-xs font-semibold text-slate-500">{label}</div><div className="mt-1 text-2xl font-bold text-slate-900">{value}</div></Card>
        ))}
      </div>
      {error && <MailNotice text={error} error />}
      {notice && <MailNotice text={notice} />}
      {workspace.supplier_release_issue ? <MailNotice text={workspace.supplier_release_issue} error /> : !canDispatch && <MailNotice text="Dispatch is closed for this version. You can still review original messages and record responses." />}

      <nav aria-label="Distribution views" className="flex flex-wrap gap-1 border-b border-slate-200">
        {views.map(({ id, title, icon: Icon }) => <button type="button" key={id} aria-current={id === activeView ? "page" : undefined} onClick={() => changeParam("tab", id)} className={cn("inline-flex items-center gap-2 border-b-2 px-4 py-3 text-sm font-semibold", id === activeView ? "border-indigo-600 text-indigo-700" : "border-transparent text-slate-500 hover:text-slate-800")}><Icon size={15} />{title}</button>)}
      </nav>

      {activeView === "invitations" && <div className="space-y-5">
        {canDispatch && <Card className="p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div><h2 className="font-semibold text-slate-900">Select suppliers</h2><p className="mt-1 text-sm text-slate-500">Invitations go to the simulated outbox.</p></div>
            {selectable.length > 0 && <Button variant="outline" size="sm" disabled={working} onClick={() => { setSelected(selectable.map((supplier) => supplier.id)); setPreviews([]); }}>Select all available</Button>}
          </div>
          <div className="mt-4 grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
            {selectable.map((supplier) => <label key={supplier.id} className="flex gap-3 rounded-lg border border-slate-200 p-3 text-sm">
              <input type="checkbox" disabled={working} checked={selected.includes(supplier.id)} onChange={(event) => {
                setSelected(event.target.checked ? [...selected, supplier.id] : selected.filter((id) => id !== supplier.id)); setPreviews([]);
              }} className="accent-indigo-600" />
              <span><span className="block font-semibold text-slate-800">{supplier.display_name}</span><span className="text-xs text-slate-500">{[supplier.vendor_code, supplier.city, supplier.region].filter(Boolean).join(" · ")}</span></span>
            </label>)}
          </div>
          {!selectable.length && <p className="mt-2 text-sm text-slate-500">{suppliers.length ? "All available suppliers have invitations for this version." : "The vendor master is empty."}</p>}
          {selectable.length > 0 && <Button size="sm" className="mt-4" disabled={!selected.length || working} onClick={() => void run(async () => setPreviews(await distributionApi.preview(eventId, versionId, selected)))}><Mail size={15} /> Preview invitations</Button>}
          {!!previews.length && <div className="mt-5 space-y-3 rounded-lg border border-indigo-100 bg-indigo-50/50 p-4">
            <h3 className="text-sm font-semibold text-slate-900">Simulated invitation preview</h3>
            {previews.map((preview, index) => <details key={preview.vendor_id} open={index === 0} className="rounded-lg border border-slate-200 bg-white p-3 text-sm">
              <summary className="cursor-pointer font-semibold">{preview.supplier}</summary>
              <div className="mt-2 space-y-2 text-slate-600"><div>From {preview.sender} · To {preview.recipient}</div><div className="font-semibold">{preview.subject}</div><p className="whitespace-pre-wrap">{preview.body}</p><div className="flex flex-wrap gap-2">{preview.filenames.map((name) => <MailBadge key={name}>{name}</MailBadge>)}</div></div>
            </details>)}
            <Button size="sm" disabled={working} onClick={() => dispatchInvitations(previews.map((preview) => preview.vendor_id))}><Send size={14} /> Confirm simulated dispatch</Button>
          </div>}
        </Card>}

        <Card className="p-5">
          <div className="flex flex-wrap items-center justify-between gap-3"><h2 className="font-semibold">Supplier tracking</h2>
            <Button variant="outline" size="sm" disabled={working || workspace.invitations.filter((invitation) => invitation.can_simulate).length < 5} onClick={() => simulate()}>Simulate all five responses</Button>
          </div>
          {workspace.fixture_issue && <p role="note" className="mt-2 rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900"><strong>Synthetic demo data:</strong> {workspace.fixture_issue}</p>}
          {!workspace.invitations.length ? <p className="mt-3 text-sm text-slate-500">No simulated invitations for this issued version.</p> : <ul className="mt-4 divide-y divide-slate-100">
            {workspace.invitations.map((invitation) => <li key={invitation.id} className="flex flex-wrap items-center gap-3 py-3 text-sm">
              <div className="min-w-44 grow"><div className="font-semibold text-slate-800">{invitation.supplier}</div><div className="text-xs text-slate-500">{invitation.response_count} responses · {timeLabel(invitation.simulated_sent_at)}</div></div>
              {invitation.participation === "dispatch_failed" ? <>
                <div className="text-xs text-rose-700"><strong>Dispatch failed</strong> · {invitation.dispatch_attempts} attempt(s)<br />{invitation.dispatch_error}</div>
                {canDispatch && <Button size="sm" variant="outline" disabled={working} onClick={() => dispatchInvitations([invitation.vendor_id])}>Retry invitation<span className="sr-only"> for {invitation.supplier}</span></Button>}
              </> : invitation.participation === "received" ? <MailBadge color="green">Received</MailBadge> : <select className={cn(fieldClass, "w-auto")} aria-label={`${invitation.supplier} participation`} value={invitation.participation} disabled={working} onChange={(event) => updateParticipation(invitation, event.target.value as Invitation["participation"])}>
                <option value="awaiting_response">Awaiting response</option><option value="acknowledged">Acknowledged</option><option value="declined">Declined</option>
              </select>}
              {invitation.outbox_id && <Link className="text-xs font-semibold text-indigo-700 hover:underline" to={messageUrl(eventId, invitation.outbox_id)}>View invitation</Link>}
              {invitation.can_simulate && <Button size="sm" variant="outline" disabled={working} onClick={() => simulate(invitation.vendor_id)}>Simulate reply<span className="sr-only"> from {invitation.supplier}</span></Button>}
            </li>)}
          </ul>}
        </Card>
      </div>}
      {activeView === "outbox" && <MessageTable messages={workspace.messages.filter((message) => message.direction === "outbound")} empty="The simulated outbox is empty for this version." />}
      {activeView === "inbox" && <MessageTable messages={workspace.messages.filter((message) => message.direction === "inbound")} empty="No supplier replies have arrived for this version." />}
      {activeView === "comparison" && <ComparisonWorkspace eventId={eventId} versionId={versionId} />}
      {activeView === "snapshot" && <div className="space-y-4">
        <Card className="space-y-4 p-5">
          <div className="flex flex-wrap justify-between gap-3"><h2 className="font-semibold">Published requirements</h2><span className="text-xs text-slate-500">Issued {timeLabel(requirements.published_at)}</span></div>
          <p className="whitespace-pre-wrap text-sm text-slate-700">{requirements.objective}</p>
          <p className="text-sm text-slate-600">{requirements.delivery_location} · {requirements.base_currency}</p>
          {requirements.revision_reason && <p className="text-sm text-slate-600">Revision reason — {requirements.revision_reason}</p>}
          {requirements.predecessor_id && versions.versions.some(({ id }) => id === requirements.predecessor_id) && <button className="text-sm font-semibold text-indigo-700 hover:underline" onClick={() => changeParam("version", requirements.predecessor_id!)}>View predecessor version</button>}
          <p className="whitespace-pre-wrap text-sm text-slate-700">{requirements.commercial_terms}</p>
          {requirements.quantity_basis && <div className="space-y-1 border-t border-slate-100 pt-3 text-sm text-slate-700">
            <p className="font-semibold">Quotation quantity basis</p>
            {requirements.quantity_basis.totals.map((total) => <p key={total.unit}>
              {Number(total.quotation_quantity).toLocaleString()} {total.unit.replaceAll("_", " ")} · {requirements.quantity_basis?.quantity_period.replaceAll("_", " ")}
              {total.estimated_contract_quantity && ` · ${Number(total.estimated_contract_quantity).toLocaleString()} estimated over ${requirements.quantity_basis?.contract_months} months`}
            </p>)}
            {!!requirements.quantity_basis.allocations.length && <ul className="flex flex-wrap gap-x-4 gap-y-1">
              {requirements.quantity_basis.allocations.map((allocation) => <li key={allocation.location}>{allocation.location} · {Number(allocation.percent)}%</li>)}
            </ul>}
          </div>}
          <details className="border-t border-slate-100 pt-3"><summary className="cursor-pointer text-sm font-semibold">Line items ({requirements.lines.length})</summary><ul className="mt-2 divide-y divide-slate-100">{requirements.lines.map((line) => <li key={line.id} className="py-2 text-sm"><strong>{line.line_code}</strong> · {line.description} · {line.quantity ?? "Quantity pending"} {line.uom}<div className="whitespace-pre-wrap break-words text-xs text-slate-500">{line.specifications}</div><div className="text-xs text-slate-500">{line.delivery_requirement}</div></li>)}</ul></details>
          <details className="border-t border-slate-100 pt-3"><summary className="cursor-pointer text-sm font-semibold">Supplier questionnaire ({requirements.questionnaire.length})</summary><ul className="mt-2 divide-y divide-slate-100">{requirements.questionnaire.map((question) => <li key={question.question_code} className="py-2 text-sm"><strong>{question.question_code}</strong> · {question.prompt} {question.mandatory && <MailBadge color="amber">Mandatory</MailBadge>}{question.evidence_required && <MailBadge>Evidence required</MailBadge>}<div className="text-xs text-slate-500">{question.evaluation_rule}</div></li>)}</ul></details>
        </Card>
        {requirements.status === "published" && !versions.has_draft && <Card className="p-5">
          <h2 className="font-semibold">Start a revision</h2>
          <form className="mt-3 flex flex-wrap items-end gap-3" onSubmit={beginRevision}>
            <label className="grow text-sm text-slate-700">Revision reason<input className={cn(fieldClass, "mt-1")} value={revisionReason} onChange={(event) => setRevisionReason(event.target.value)} required maxLength={1000} /></label>
            <Button type="submit" disabled={working || !revisionReason.trim()}>Create revision draft</Button>
          </form>
        </Card>}
      </div>}
    </div>
  );
}
