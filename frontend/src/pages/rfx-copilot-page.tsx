import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  Check,
  CheckCircle2,
  ClipboardList,
  FilePlus2,
  FileSpreadsheet,
  FileText,
  LoaderCircle,
  MessageSquareText,
  PackageOpen,
  Plus,
  Send,
  Sparkles,
  Trash2,
} from "lucide-react";
import { ApiError, sourceIqApi, type DraftLine, type DraftQuestion, type RfxConversation } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { cn } from "@/lib/cn";

type DraftTab = "scope" | "line_items" | "questionnaire" | "terms";

const tabs: Array<{ id: DraftTab; label: string; icon: typeof FileText }> = [
  { id: "scope", label: "Scope", icon: FileText },
  { id: "line_items", label: "Line items", icon: PackageOpen },
  { id: "questionnaire", label: "Questionnaire", icon: ClipboardList },
  { id: "terms", label: "Terms", icon: CheckCircle2 },
];

function messageFrom(error: unknown) {
  return error instanceof ApiError ? error.message : "The request failed. Please try again.";
}

function TextField({
  label,
  value,
  onChange,
  placeholder,
  multiline = false,
  source,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  multiline?: boolean;
  source?: string;
}) {
  const classes =
    "w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-800 outline-none transition placeholder:text-slate-400 focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100";
  return (
    <div className="space-y-1.5">
      <label className="block space-y-1.5">
        <span className="text-xs font-semibold text-slate-700">{label}</span>
        {multiline ? (
          <textarea
            value={value}
            onChange={(event) => onChange(event.target.value)}
            placeholder={placeholder}
            rows={4}
            className={cn(classes, "resize-y")}
          />
        ) : (
          <input
            value={value}
            onChange={(event) => onChange(event.target.value)}
            placeholder={placeholder}
            className={classes}
          />
        )}
      </label>
      <SourceLabel source={source} />
    </div>
  );
}

function SourceLabel({ source, field }: { source?: string; field?: string }) {
  const label = source === "buyer_provided"
    ? "Buyer-provided"
    : source === "buyer_approved_assumption"
      ? "Buyer-approved assumption"
      : source === "proposed_assumption"
        ? "Proposed assumption · unapproved"
        : "Not provided";
  const color = source === "buyer_provided"
    ? "text-sky-700"
    : source === "buyer_approved_assumption"
      ? "text-emerald-700"
      : source === "proposed_assumption"
        ? "text-amber-700"
        : "text-slate-400";
  return (
    <span className={cn("block text-[10px]", color)}>
      {field ? `${field}: ` : "Origin: "}{label}
    </span>
  );
}

function formatBusinessDateTime(value: string | null, timeZone: string) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(date);
  const part = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((item) => item.type === type)?.value ?? "";
  return `${part("year")}-${part("month")}-${part("day")}T${part("hour")}:${part("minute")}`;
}

export function RfxCopilotPage() {
  const [draft, setDraft] = useState<RfxConversation | null>(null);
  const [tab, setTab] = useState<DraftTab>("scope");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const messageEnd = useRef<HTMLDivElement>(null);
  const initialized = useRef(false);

  useEffect(() => {
    if (initialized.current) return;
    initialized.current = true;
    const savedId = sessionStorage.getItem("sourceiq-rfx-conversation");
    const load = savedId
      ? sourceIqApi.getRfxConversation(savedId).catch(() => sourceIqApi.createRfxConversation())
      : sourceIqApi.createRfxConversation();
    load
      .then((result) => {
        sessionStorage.setItem("sourceiq-rfx-conversation", result.conversation_id);
        setDraft(result);
      })
      .catch((reason: unknown) => setError(messageFrom(reason)));
  }, []);

  useEffect(() => {
    messageEnd.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [draft?.messages.length, busy]);

  async function sendMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft || !message.trim() || busy) return;
    const content = message.trim();
    setMessage("");
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      setDraft(await sourceIqApi.sendRfxMessage(draft.conversation_id, content));
    } catch (reason) {
      setMessage(content);
      setError(messageFrom(reason));
    } finally {
      setBusy(false);
    }
  }

  async function updateDraft(patch: Record<string, unknown>, confirmation = "Draft updated.") {
    if (!draft) return;
    setSaving(true);
    setError(null);
    try {
      setDraft(await sourceIqApi.updateRfxDraft(draft.conversation_id, patch));
      setNotice(confirmation);
    } catch (reason) {
      setError(messageFrom(reason));
    } finally {
      setSaving(false);
    }
  }

  async function importSpreadsheet(file?: File) {
    if (!draft || !file) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const result = await sourceIqApi.importRfxSpreadsheet(draft.conversation_id, file);
      setDraft(result);
      setTab("line_items");
      setNotice(
        `Imported ${result.line_items.length} line item${result.line_items.length === 1 ? "" : "s"} from ${file.name}. Review missing values before publishing.`,
      );
      if (result.import_clarifying_questions?.length) {
        setNotice(
          `Imported ${result.line_items.length} lines. The AI needs clarification: ${result.import_clarifying_questions.join(" ")}`,
        );
      }
    } catch (reason) {
      setError(messageFrom(reason));
    } finally {
      setBusy(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  }

  async function approveAssumption(fieldKey: string) {
    if (!draft) return;
    setSaving(true);
    setError(null);
    try {
      setDraft(await sourceIqApi.approveRfxAssumption(draft.conversation_id, fieldKey));
    } catch (reason) {
      setError(messageFrom(reason));
    } finally {
      setSaving(false);
    }
  }

  async function createAnotherDraft() {
    if (!window.confirm("Start a new RFx draft? The current conversation will remain saved.")) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const newDraft = await sourceIqApi.createRfxConversation();
      sessionStorage.setItem("sourceiq-rfx-conversation", newDraft.conversation_id);
      setDraft(newDraft);
      setTab("scope");
    } catch (reason) {
      setError(messageFrom(reason));
    } finally {
      setBusy(false);
    }
  }

  async function publishDraft() {
    if (!draft) return;
    const confirmed = window.confirm(
      "Publish this RFx as an immutable versioned snapshot? This is an explicit buyer approval.",
    );
    if (!confirmed) return;
    setSaving(true);
    setError(null);
    try {
      const published = await sourceIqApi.publishRfx(draft.conversation_id);
      setDraft(published);
      sessionStorage.removeItem("sourceiq-rfx-conversation");
      setNotice(`Published RFx version ${published.published_version}.`);
    } catch (reason) {
      setError(messageFrom(reason));
    } finally {
      setSaving(false);
    }
  }

  if (!draft) {
    return (
      <div className="flex min-h-[65vh] items-center justify-center">
        {error ? (
          <div className="max-w-md rounded-xl border border-rose-200 bg-rose-50 p-5 text-sm text-rose-800" role="alert">
            {error}
          </div>
        ) : (
          <div className="flex items-center gap-3 text-sm text-slate-500">
            <LoaderCircle className="animate-spin" size={18} />
            Opening your RFx workspace…
          </div>
        )}
      </div>
    );
  }

  const published = draft.version.status === "published";

  return (
    <div className="mx-auto max-w-[1600px] space-y-5">
      <div className="flex flex-col justify-between gap-4 xl:flex-row xl:items-end">
        <div>
          <div className="mb-2 inline-flex items-center gap-1.5 rounded-full border border-indigo-100 bg-white px-2.5 py-1 text-[11px] font-semibold text-indigo-700">
            <Sparkles size={13} /> AI-assisted RFx drafting
          </div>
          <h1 className="text-[26px] font-bold tracking-tight text-slate-900">Build an RFx together</h1>
          <p className="mt-1 text-sm text-slate-500">
            Tell the co-pilot what you need. Review every field and proposed assumption before publishing.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className={cn("rounded-full px-3 py-1.5 text-xs font-semibold", published ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700")}>
            {published ? `Published · v${draft.published_version}` : "Draft · v1"}
          </span>
          <Button type="button" variant="outline" onClick={createAnotherDraft}>
            <FilePlus2 size={14} /> New draft
          </Button>
          <Button
            type="button"
            disabled={saving || published || draft.missing_required_fields.length > 0 || draft.pending_assumptions.length > 0}
            onClick={publishDraft}
            title={
              draft.missing_required_fields.length
                ? `Missing: ${draft.missing_required_fields.join(", ")}`
                : draft.pending_assumptions.length
                  ? "Review and approve proposed assumptions first"
                  : undefined
            }
          >
            <Check size={15} /> {saving ? "Publishing…" : "Review & publish"}
          </Button>
        </div>
      </div>

      {error && (
        <div role="alert" className="flex items-start justify-between gap-4 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          <span>{error}</span>
          <button type="button" className="font-semibold" onClick={() => setError(null)}>Dismiss</button>
        </div>
      )}
      {notice && (
        <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {notice}
        </div>
      )}

      <div className="grid items-start gap-5 xl:grid-cols-[minmax(350px,0.82fr)_minmax(600px,1.35fr)]">
        <Card className="flex h-[min(760px,calc(100vh-220px))] min-h-[580px] flex-col overflow-hidden">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
            <div className="flex items-center gap-3">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700">
                <MessageSquareText size={17} />
              </div>
              <div>
                <div className="text-sm font-semibold text-slate-900">RFx co-pilot</div>
                <div className="text-[11px] text-slate-500">Real AI · Responses API</div>
              </div>
            </div>
            <Sparkles className="text-indigo-400" size={17} />
          </div>

          <div className="flex-1 space-y-4 overflow-y-auto bg-slate-50/60 px-4 py-5 sm:px-5">
            {draft.messages.length === 0 && (
              <div className="rounded-xl border border-indigo-100 bg-white p-4 shadow-sm">
                <p className="text-sm font-semibold text-slate-800">Start with your sourcing need</p>
                <p className="mt-1.5 text-xs leading-5 text-slate-500">
                  Share the category, what you are buying, known quantities and constraints. The co-pilot will ask about gaps rather than assume critical requirements.
                </p>
                <div className="mt-3 flex flex-wrap gap-2">
                  {["I need help drafting a corrugated packaging RFQ.", "Ask me what information is missing before you create the draft."].map((prompt) => (
                    <button
                      type="button"
                      key={prompt}
                      disabled={busy || published}
                      onClick={() => setMessage(prompt)}
                      className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-left text-[11px] text-slate-600 hover:border-indigo-200 hover:text-indigo-700 disabled:opacity-50"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {draft.messages.map((item) => (
              <div key={item.id} className={cn("flex", item.role === "user" ? "justify-end" : "justify-start")}>
                <div className={cn(
                  "max-w-[92%] whitespace-pre-wrap rounded-2xl px-4 py-3 text-sm leading-6",
                  item.role === "user"
                    ? "rounded-br-md bg-indigo-600 text-white"
                    : "rounded-bl-md border border-slate-200 bg-white text-slate-700 shadow-sm",
                )}>
                  {item.content}
                </div>
              </div>
            ))}
            {busy && (
              <div className="flex items-center gap-2 text-xs text-slate-500">
                <LoaderCircle size={15} className="animate-spin text-indigo-600" />
                Interpreting your requirement…
              </div>
            )}
            <div ref={messageEnd} />
          </div>

          <div className="border-t border-slate-100 bg-white p-4">
            <form onSubmit={sendMessage} className="rounded-xl border border-slate-200 bg-white p-2 shadow-sm focus-within:border-indigo-300 focus-within:ring-4 focus-within:ring-indigo-50">
              <textarea
                value={message}
                onChange={(event) => setMessage(event.target.value)}
                disabled={busy || published}
                maxLength={12000}
                rows={3}
                aria-label="Message the RFx co-pilot"
                placeholder="Describe a requirement, ask a question, or request a draft change…"
                className="w-full resize-none border-0 bg-transparent px-2 py-1.5 text-sm text-slate-800 outline-none placeholder:text-slate-400 disabled:opacity-50"
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault();
                    event.currentTarget.form?.requestSubmit();
                  }
                }}
              />
              <div className="flex items-center justify-between border-t border-slate-100 px-1 pt-2">
                <div className="flex items-center gap-1">
                  <input
                    ref={fileInput}
                    type="file"
                    accept=".xlsx"
                    className="hidden"
                    onChange={(event) => void importSpreadsheet(event.target.files?.[0])}
                  />
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    disabled={busy || published}
                    onClick={() => fileInput.current?.click()}
                  >
                    <FileSpreadsheet size={14} /> Import .xlsx
                  </Button>
                </div>
                <Button type="submit" size="sm" disabled={busy || published || !message.trim()} aria-label="Send message">
                  {busy ? <LoaderCircle size={15} className="animate-spin" /> : <Send size={14} />}
                  Send
                </Button>
              </div>
            </form>
            <p className="mt-2 px-1 text-[10px] leading-4 text-slate-400">
              AI suggestions remain unconfirmed until you approve them. Do not send sensitive supplier information.
            </p>
          </div>
        </Card>

        <Card className="min-h-[580px] overflow-hidden">
          <div className="flex flex-col justify-between gap-3 border-b border-slate-100 px-5 py-4 sm:flex-row sm:items-center">
            <div>
              <div className="text-sm font-semibold text-slate-900">Live RFx draft</div>
              <div className="mt-0.5 text-[11px] text-slate-500">Saved in the database · editable at any time before publish</div>
            </div>
            <div className="flex items-center gap-1.5 text-[11px] text-slate-500">
              <span className="h-2 w-2 rounded-full bg-emerald-500" /> Auto-saved after each change
            </div>
          </div>

          <div className="flex gap-1 overflow-x-auto border-b border-slate-100 px-3 pt-2">
            {tabs.map(({ id, label, icon: Icon }) => (
              <button
                type="button"
                key={id}
                onClick={() => setTab(id)}
                className={cn(
                  "inline-flex shrink-0 items-center gap-2 border-b-2 px-3 py-3 text-xs font-semibold transition",
                  tab === id ? "border-indigo-600 text-indigo-700" : "border-transparent text-slate-500 hover:text-slate-800",
                )}
              >
                <Icon size={14} /> {label}
                {id === "line_items" && <span className="rounded-full bg-slate-100 px-1.5 py-0.5 text-[10px]">{draft.line_items.length}</span>}
                {id === "questionnaire" && <span className="rounded-full bg-slate-100 px-1.5 py-0.5 text-[10px]">{draft.questionnaire.length}</span>}
              </button>
            ))}
          </div>

          <div className="space-y-5 p-5 sm:p-6">
            {draft.pending_assumptions.length > 0 && (
              <section className="rounded-xl border border-amber-200 bg-amber-50/70 p-4">
                <div className="flex items-center gap-2 text-xs font-bold text-amber-900">
                  <Sparkles size={14} /> Proposed assumptions · buyer review required
                </div>
                <ul className="mt-3 space-y-2">
                  {draft.pending_assumptions.map((assumption) => (
                    <li key={assumption.field_key} className="flex flex-col justify-between gap-2 rounded-lg border border-amber-100 bg-white/80 p-3 sm:flex-row sm:items-center">
                      <div className="min-w-0">
                        <div className="truncate text-[11px] font-semibold text-slate-700">{assumption.field_key}</div>
                        <div className="mt-0.5 break-words text-xs text-slate-600">{assumption.value || "Proposed value"}</div>
                      </div>
                      <Button type="button" size="sm" variant="outline" disabled={saving || published} onClick={() => void approveAssumption(assumption.field_key)}>
                        <Check size={13} /> Approve
                      </Button>
                    </li>
                  ))}
                </ul>
              </section>
            )}

            {tab === "scope" && (
              <ScopeEditor draft={draft} busy={saving || published} onSave={updateDraft} />
            )}
            {tab === "line_items" && (
              <LineItemsEditor draft={draft} busy={saving || published} onSave={updateDraft} />
            )}
            {tab === "questionnaire" && (
              <QuestionnaireEditor draft={draft} busy={saving || published} onSave={updateDraft} />
            )}
            {tab === "terms" && (
              <TermsEditor draft={draft} busy={saving || published} onSave={updateDraft} />
            )}

            <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
              <div className="flex items-center justify-between gap-4">
                <div>
                  <div className="text-xs font-semibold text-slate-800">Ready to publish?</div>
                  <div className="mt-1 text-[11px] leading-5 text-slate-500">
                    {draft.missing_required_fields.length
                      ? `${draft.missing_required_fields.length} required field${draft.missing_required_fields.length === 1 ? "" : "s"} still need attention.`
                      : draft.pending_assumptions.length
                        ? "Approve or replace all proposed assumptions first."
                        : "Required fields are complete. Publishing still needs your confirmation."}
                  </div>
                </div>
                {draft.missing_required_fields.length === 0 && draft.pending_assumptions.length === 0 && (
                  <CheckCircle2 className="shrink-0 text-emerald-600" size={19} />
                )}
              </div>
              {draft.missing_required_fields.length > 0 && (
                <ul className="mt-3 flex flex-wrap gap-1.5">
                  {draft.missing_required_fields.map((field) => (
                    <li key={field} className="rounded-full border border-rose-100 bg-white px-2.5 py-1 text-[10px] font-medium text-rose-700">{field}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}

function ScopeEditor({
  draft,
  busy,
  onSave,
}: {
  draft: RfxConversation;
  busy: boolean;
  onSave: (patch: Record<string, unknown>) => Promise<void>;
}) {
  const [values, setValues] = useState({
    title: draft.event.title,
    objective: draft.event.objective,
    delivery_location: draft.event.delivery_location,
    delivery_date: draft.version.delivery_date?.slice(0, 10) ?? "",
    response_deadline: formatBusinessDateTime(
      draft.version.response_deadline,
      draft.business_timezone,
    ),
  });
  useEffect(() => {
    setValues({
      title: draft.event.title,
      objective: draft.event.objective,
      delivery_location: draft.event.delivery_location,
      delivery_date: draft.version.delivery_date?.slice(0, 10) ?? "",
      response_deadline: formatBusinessDateTime(
        draft.version.response_deadline,
        draft.business_timezone,
      ),
    });
  }, [draft]);
  function set(key: keyof typeof values, value: string) {
    setValues((current) => ({ ...current, [key]: value }));
  }
  return (
    <section className="space-y-4">
      <div>
        <h2 className="text-sm font-semibold text-slate-900">Sourcing scope</h2>
        <p className="mt-1 text-xs text-slate-500">Facts you enter here are recorded as buyer-provided.</p>
      </div>
      <TextField label="RFx title *" value={values.title} onChange={(value) => set("title", value)} placeholder="Name this sourcing event" source={draft.field_provenance.title?.source} />
      <TextField label="Objective *" value={values.objective} onChange={(value) => set("objective", value)} placeholder="What outcome should this RFx achieve?" multiline source={draft.field_provenance.objective?.source} />
      <TextField label="Delivery location *" value={values.delivery_location} onChange={(value) => set("delivery_location", value)} placeholder="City, site, or delivery hub" source={draft.field_provenance.delivery_location?.source} />
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block space-y-1.5">
          <span className="text-xs font-semibold text-slate-700">Delivery date</span>
          <input type="date" value={values.delivery_date} onChange={(event) => set("delivery_date", event.target.value)} className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm" />
          <SourceLabel source={draft.field_provenance.delivery_date?.source} />
        </label>
        <label className="block space-y-1.5">
          <span className="text-xs font-semibold text-slate-700">Response deadline * (India time)</span>
          <input type="datetime-local" value={values.response_deadline} onChange={(event) => set("response_deadline", event.target.value)} className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm" />
          <span className="block text-[10px] text-slate-500">Stored in UTC and displayed in {draft.business_timezone}. A date-only deadline uses the proposed 17:00 local default and requires confirmation.</span>
          <SourceLabel source={draft.field_provenance.response_deadline?.source} />
        </label>
      </div>
      <Button type="button" disabled={busy} onClick={() => void onSave({
        ...values,
        delivery_date: values.delivery_date || null,
        response_deadline: values.response_deadline || null,
      })}>
        <Check size={14} /> Save scope
      </Button>
    </section>
  );
}

function LineItemsEditor({
  draft,
  busy,
  onSave,
}: {
  draft: RfxConversation;
  busy: boolean;
  onSave: (patch: Record<string, unknown>, confirmation?: string) => Promise<void>;
}) {
  const [lines, setLines] = useState<DraftLine[]>(draft.line_items);
  useEffect(() => setLines(draft.line_items), [draft]);
  function change(index: number, field: keyof DraftLine, value: string) {
    setLines((current) => current.map((line, position) => position === index ? { ...line, [field]: value } : line));
  }
  function addLine() {
    const index = lines.length + 1;
    setLines((current) => [...current, {
      line_code: `LINE-${String(index).padStart(3, "0")}`,
      description: "",
      specifications: "",
      requested_quantity: null,
      requested_uom: "each",
      delivery_requirement: "",
    }]);
  }
  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Requested line items</h2>
          <p className="mt-1 text-xs text-slate-500">Leave unknown quantities and specifications blank; they block publishing until supplied.</p>
        </div>
        <Button type="button" variant="outline" size="sm" disabled={busy} onClick={addLine}><Plus size={14} /> Add line</Button>
      </div>
      {lines.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 py-12 text-center">
          <PackageOpen className="mx-auto text-slate-400" size={24} />
          <p className="mt-2 text-xs text-slate-500">No line items yet. Describe your requirements or import an .xlsx sheet.</p>
        </div>
      ) : (
        <div className="space-y-3">
          {lines.map((line, index) => (
            <div key={`${line.line_code}-${index}`} className="rounded-xl border border-slate-200 p-4">
              <div className="mb-3 flex items-center justify-between">
                <div className="text-xs font-bold text-slate-800">{line.line_code || `Line ${index + 1}`}</div>
                <button type="button" className="rounded p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600" aria-label={`Remove ${line.line_code}`} onClick={() => setLines((current) => current.filter((_, position) => position !== index))}>
                  <Trash2 size={14} />
                </button>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block space-y-1">
                  <span className="text-[10px] font-semibold text-slate-600">Line code</span>
                  <input value={line.line_code} onChange={(event) => change(index, "line_code", event.target.value)} className="w-full rounded-md border border-slate-200 px-2.5 py-2 text-xs" />
                </label>
                <label className="block space-y-1">
                  <span className="text-[10px] font-semibold text-slate-600">Description *</span>
                  <input value={line.description} onChange={(event) => change(index, "description", event.target.value)} className="w-full rounded-md border border-slate-200 px-2.5 py-2 text-xs" placeholder="Buyer requirement" />
                </label>
                <label className="block space-y-1">
                  <span className="text-[10px] font-semibold text-slate-600">Quantity *</span>
                  <input type="number" min="0" step="any" value={line.requested_quantity ?? ""} onChange={(event) => change(index, "requested_quantity", event.target.value)} className="w-full rounded-md border border-slate-200 px-2.5 py-2 text-xs" />
                </label>
                <label className="block space-y-1">
                  <span className="text-[10px] font-semibold text-slate-600">Unit of measure *</span>
                  <input value={line.requested_uom ?? ""} onChange={(event) => change(index, "requested_uom", event.target.value)} className="w-full rounded-md border border-slate-200 px-2.5 py-2 text-xs" placeholder="e.g. carton, kg, each" />
                </label>
                <label className="block space-y-1 sm:col-span-2">
                  <span className="text-[10px] font-semibold text-slate-600">Technical specifications *</span>
                  <textarea rows={2} value={line.specifications} onChange={(event) => change(index, "specifications", event.target.value)} className="w-full rounded-md border border-slate-200 px-2.5 py-2 text-xs" placeholder="Only specifications confirmed by the buyer" />
                </label>
              </div>
              <div className="mt-3 grid gap-1 border-t border-slate-100 pt-2 sm:grid-cols-2">
                <SourceLabel field="Description" source={draft.field_provenance[`line_items.${line.line_code}.description`]?.source} />
                <SourceLabel field="Quantity" source={draft.field_provenance[`line_items.${line.line_code}.requested_quantity`]?.source} />
                <SourceLabel field="Unit" source={draft.field_provenance[`line_items.${line.line_code}.requested_uom`]?.source} />
                <SourceLabel field="Specifications" source={draft.field_provenance[`line_items.${line.line_code}.specifications`]?.source} />
              </div>
            </div>
          ))}
        </div>
      )}
      <Button type="button" disabled={busy} onClick={() => void onSave({ line_items: lines }, "Line items saved.")}>
        <Check size={14} /> Save line items
      </Button>
    </section>
  );
}

function QuestionnaireEditor({
  draft,
  busy,
  onSave,
}: {
  draft: RfxConversation;
  busy: boolean;
  onSave: (patch: Record<string, unknown>, confirmation?: string) => Promise<void>;
}) {
  const [questions, setQuestions] = useState<DraftQuestion[]>(draft.questionnaire);
  useEffect(() => setQuestions(draft.questionnaire), [draft]);
  return (
    <section className="space-y-4">
      <div className="flex items-end justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Supplier questionnaire</h2>
          <p className="mt-1 text-xs text-slate-500">Ask for evidence or capability information relevant to this event.</p>
        </div>
        <Button type="button" variant="outline" size="sm" disabled={busy} onClick={() => setQuestions((current) => [...current, { question_code: `Q-${current.length + 1}`, prompt: "", answer_type: "text", mandatory: false }])}>
          <Plus size={14} /> Add question
        </Button>
      </div>
      {questions.length === 0 && (
        <div className="rounded-xl border border-dashed border-slate-300 py-10 text-center text-xs text-slate-500">
          No questions yet. Ask the co-pilot to generate a questionnaire for this RFx.
        </div>
      )}
      {questions.map((question, index) => (
        <div key={`${question.question_code}-${index}`} className="flex gap-3 rounded-xl border border-slate-200 p-3">
          <div className="flex-1 space-y-2">
            <input value={question.question_code} onChange={(event) => setQuestions((current) => current.map((item, position) => position === index ? { ...item, question_code: event.target.value } : item))} className="w-28 rounded-md border border-slate-200 px-2.5 py-1.5 text-[11px]" aria-label="Question code" />
            <textarea rows={2} value={question.prompt} onChange={(event) => setQuestions((current) => current.map((item, position) => position === index ? { ...item, prompt: event.target.value } : item))} className="w-full rounded-md border border-slate-200 px-2.5 py-2 text-xs" placeholder="Supplier question" />
            <SourceLabel field="Question" source={draft.field_provenance[`questionnaire.${question.question_code}`]?.source} />
            <label className="inline-flex items-center gap-2 text-[11px] text-slate-600">
              <input type="checkbox" checked={question.mandatory} onChange={(event) => setQuestions((current) => current.map((item, position) => position === index ? { ...item, mandatory: event.target.checked } : item))} />
              Required response
            </label>
          </div>
          <button type="button" className="self-start rounded p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600" aria-label={`Remove ${question.question_code}`} onClick={() => setQuestions((current) => current.filter((_, position) => position !== index))}>
            <Trash2 size={14} />
          </button>
        </div>
      ))}
      <Button type="button" disabled={busy} onClick={() => void onSave({ questionnaire: questions }, "Questionnaire saved.")}>
        <Check size={14} /> Save questionnaire
      </Button>
    </section>
  );
}

function TermsEditor({
  draft,
  busy,
  onSave,
}: {
  draft: RfxConversation;
  busy: boolean;
  onSave: (patch: Record<string, unknown>, confirmation?: string) => Promise<void>;
}) {
  const [terms, setTerms] = useState(draft.version.commercial_terms);
  const [currency, setCurrency] = useState(draft.version.base_currency);
  useEffect(() => {
    setTerms(draft.version.commercial_terms);
    setCurrency(draft.version.base_currency);
  }, [draft]);
  return (
    <section className="space-y-4">
      <div>
        <h2 className="text-sm font-semibold text-slate-900">Commercial terms</h2>
        <p className="mt-1 text-xs text-slate-500">Do not treat proposed terms as buyer-approved.</p>
      </div>
      <label className="block space-y-1.5">
        <span className="text-xs font-semibold text-slate-700">Base currency</span>
        <input value={currency} maxLength={3} onChange={(event) => setCurrency(event.target.value.toUpperCase())} className="w-28 rounded-lg border border-slate-200 px-3 py-2.5 text-sm" />
        <SourceLabel source={draft.field_provenance.base_currency?.source} />
      </label>
      <TextField label="Commercial terms *" value={terms} onChange={setTerms} placeholder="Payment, taxes, freight, validity, delivery, and other commercial rules…" multiline source={draft.field_provenance.commercial_terms?.source} />
      <Button type="button" disabled={busy} onClick={() => void onSave({ commercial_terms: terms, base_currency: currency }, "Commercial terms saved.")}>
        <Check size={14} /> Save terms
      </Button>
      <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-[11px] leading-5 text-slate-500">
        Any AI-generated term is visibly marked as an unconfirmed assumption until you approve it.
      </div>
    </section>
  );
}
