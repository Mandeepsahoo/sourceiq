import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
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
import { ApiError, sourceIqApi, type ComposerAttachment, type DraftLine, type DraftQuestion, type ProcurementBasis, type RfxConversation } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { cn } from "@/lib/cn";

type DraftTab = "scope" | "line_items" | "questionnaire" | "terms";
type StagedFile =
  | { status: "uploading"; file: File; progress: number }
  | { status: "failed"; file: File; error: string }
  | { status: "uploaded"; attachment: ComposerAttachment };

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

export function RfxCopilotPage({ eventId }: { eventId?: string } = {}) {
  const navigate = useNavigate();
  const [draft, setDraft] = useState<RfxConversation | null>(null);
  const [tab, setTab] = useState<DraftTab>("scope");
  const [message, setMessage] = useState("");
  const [publishedReviews, setPublishedReviews] = useState<Array<{ question: string; answer: string }>>([]);
  const [busy, setBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [publicationReview, setPublicationReview] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [draftConflict, setDraftConflict] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [stagedFile, setStagedFile] = useState<StagedFile | null>(null);
  const [removingFile, setRemovingFile] = useState(false);
  const composerLock = useRef(false);
  const sendAttempt = useRef<{ id: string; text: string; attachmentId?: string } | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const messageEnd = useRef<HTMLDivElement>(null);
  const initialized = useRef(false);

  useEffect(() => {
    if (initialized.current) return;
    initialized.current = true;
    const savedId = sessionStorage.getItem("sourceiq-rfx-conversation");
    const load = eventId
      ? sourceIqApi.getSavedEventRfx(eventId)
      : savedId
        ? sourceIqApi.getRfxConversation(savedId).catch((reason: unknown) => {
          if (reason instanceof ApiError && reason.status === 404) return sourceIqApi.createRfxConversation();
          throw reason;
        })
        : sourceIqApi.createRfxConversation();
    load
      .then((result) => {
        if (!eventId) sessionStorage.setItem("sourceiq-rfx-conversation", result.conversation_id);
        setDraft(result);
        const attachment = result.staged_attachments?.[0];
        if (attachment) setStagedFile({ status: "uploaded", attachment });
      })
      .catch((reason: unknown) => setError(messageFrom(reason)));
  }, [eventId]);

  useEffect(() => {
    messageEnd.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [draft?.messages.length, publishedReviews.length, busy]);

  async function sendMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft || busy || saving || composerLock.current) return;
    if (stagedFile && stagedFile.status !== "uploaded") return;
    const text = message.trim();
    const attachmentId = stagedFile?.attachment.id;
    if (!text && !attachmentId) return;
    const previous = sendAttempt.current;
    const attempt = previous?.text === text && previous.attachmentId === attachmentId
      ? previous : { id: crypto.randomUUID(), text, attachmentId };
    sendAttempt.current = attempt;
    composerLock.current = true;
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      const result = await sourceIqApi.sendRfxMessage(draft.conversation_id, text, attachmentId ? [attachmentId] : [], attempt.id);
      setDraft(result);
      if (draft.version.status !== "draft" && result.latest_reply) {
        const answer = result.latest_reply.message;
        setPublishedReviews((reviews) => [...reviews, { question: text, answer }]);
      }
      setMessage("");
      setStagedFile(null);
      sendAttempt.current = null;
      if (attachmentId && result.requirement_import?.status === "imported") setTab("line_items");
    } catch (reason) {
      const refreshed = await sourceIqApi.getRfxConversation(draft.conversation_id).catch(() => null);
      if (refreshed) setDraft(refreshed);
      if (refreshed?.messages.some((item) => item.id === attempt.id)) {
        setMessage("");
        setStagedFile(null);
        sendAttempt.current = null;
      }
      setError(messageFrom(reason));
    } finally {
      composerLock.current = false;
      setBusy(false);
    }
  }

  async function retryMessage() {
    if (!draft?.retry_message_id || busy || composerLock.current) return;
    composerLock.current = true;
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      setDraft(await sourceIqApi.retryRfxMessage(draft.conversation_id, draft.retry_message_id));
    } catch (reason) {
      setError(messageFrom(reason));
    } finally {
      composerLock.current = false;
      setBusy(false);
    }
  }

  async function updateDraft(patch: Record<string, unknown>, confirmation = "Draft updated.") {
    if (!draft) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      setDraft(await sourceIqApi.updateRfxDraft(draft.conversation_id, patch, draft.draft_revision));
      setDraftConflict(false);
      setNotice(confirmation);
    } catch (reason) {
      setDraftConflict(reason instanceof ApiError && reason.status === 412);
      setError(messageFrom(reason));
    } finally {
      setSaving(false);
    }
  }

  async function reloadSavedDraft() {
    if (!draft || busy || saving) return;
    if (!window.confirm("Load the saved RFx? Unsaved form edits in this tab will be discarded.")) return;
    setSaving(true);
    try {
      const saved = await sourceIqApi.getRfxConversation(draft.conversation_id);
      setDraft(saved);
      const attachment = saved.staged_attachments?.[0];
      setStagedFile(attachment ? { status: "uploaded", attachment } : null);
      setDraftConflict(false);
      setError(null);
    } catch (reason) {
      setError(messageFrom(reason));
    } finally {
      setSaving(false);
    }
  }

  async function uploadAttachment(file?: File) {
    if (!draft || !file || busy || saving || composerLock.current) return;
    composerLock.current = true;
    setError(null);
    setStagedFile({ status: "uploading", file, progress: 0 });
    try {
      const attachment = await sourceIqApi.stageRfxAttachment(draft.conversation_id, file, (progress) => {
        setStagedFile({ status: "uploading", file, progress });
      });
      setStagedFile({ status: "uploaded", attachment });
    } catch (reason) {
      setStagedFile({ status: "failed", file, error: messageFrom(reason) });
    } finally {
      composerLock.current = false;
      if (fileInput.current) fileInput.current.value = "";
    }
  }

  async function removeAttachment() {
    if (!draft || !stagedFile || composerLock.current) return;
    if (stagedFile.status === "failed") {
      setStagedFile(null);
      return;
    }
    if (stagedFile.status !== "uploaded") return;
    composerLock.current = true;
    setRemovingFile(true);
    try {
      await sourceIqApi.removeRfxAttachment(draft.conversation_id, stagedFile.attachment.id);
      setStagedFile(null);
    } catch (reason) {
      setError(messageFrom(reason));
    } finally {
      setRemovingFile(false);
      composerLock.current = false;
    }
  }

  async function approveAssumption(fieldKey: string) {
    if (!draft) return;
    setSaving(true);
    setError(null);
    try {
      setDraft(await sourceIqApi.approveRfxAssumption(draft.conversation_id, fieldKey, draft.draft_revision));
      setDraftConflict(false);
    } catch (reason) {
      setDraftConflict(reason instanceof ApiError && reason.status === 412);
      setError(messageFrom(reason));
    } finally {
      setSaving(false);
    }
  }

  async function createAnotherDraft() {
    if (busy || saving || composerLock.current) return;
    if (!window.confirm("Start a new RFx draft? The current conversation will remain saved.")) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const newDraft = await sourceIqApi.createRfxConversation();
      sessionStorage.setItem("sourceiq-rfx-conversation", newDraft.conversation_id);
      if (eventId) {
        navigate("/events/new");
        return;
      }
      setDraft(newDraft);
      setDraftConflict(false);
      setTab("scope");
      setMessage("");
      setStagedFile(null);
      sendAttempt.current = null;
    } catch (reason) {
      setError(messageFrom(reason));
    } finally {
      setBusy(false);
    }
  }

  async function publishDraft() {
    if (!draft || busy || saving || composerLock.current || draft.draft_revision !== publicationReview) return;
    setSaving(true);
    setError(null);
    try {
      const published = await sourceIqApi.publishRfx(draft.conversation_id, draft.draft_revision);
      setDraft(published);
      setPublicationReview(null);
      setDraftConflict(false);
      if (sessionStorage.getItem("sourceiq-rfx-conversation") === draft.conversation_id) {
        sessionStorage.removeItem("sourceiq-rfx-conversation");
      }
      setNotice(`Published RFx version ${published.published_version}.`);
    } catch (reason) {
      setDraftConflict(reason instanceof ApiError && reason.status === 412);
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
            <Link to="/" className="mt-2 block font-semibold underline">Return to sourcing events</Link>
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

  const published = draft.version.status !== "draft";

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
            {draft.version.status === "superseded" ? "Superseded" : published ? "Published" : "Draft"} · v{draft.version.version_number}
          </span>
          <Button type="button" variant="outline" onClick={createAnotherDraft}>
            <FilePlus2 size={14} /> New draft
          </Button>
          {published ? <Link to={`/events/${draft.event.id}/distribution?version=${draft.version.id}`} className="inline-flex h-10 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-semibold text-white">Distribute RFx</Link> : <Button
            type="button"
            disabled={saving || published || draft.missing_required_fields.length > 0 || draft.pending_assumptions.length > 0}
            onClick={() => setPublicationReview(draft.draft_revision)}
            title={
              draft.missing_required_fields.length
                ? `Missing: ${draft.missing_required_fields.join(", ")}`
                : draft.pending_assumptions.length
                  ? "Review and approve proposed assumptions first"
                  : undefined
            }
          >
            <Check size={15} /> {saving ? "Publishing…" : "Review & publish"}
          </Button>}
        </div>
      </div>

      {!published && publicationReview && <Card role="region" aria-label="Publication review" className="space-y-3 border-indigo-200 p-5">
        <div><h2 className="font-semibold text-slate-900">Review publication</h2><p className="mt-1 text-sm text-slate-500">Confirm the RFx snapshot that suppliers will receive.</p></div>
        <dl className="grid gap-3 text-sm sm:grid-cols-3">
          <div><dt className="text-xs text-slate-500">RFx</dt><dd className="font-semibold">{draft.event.title}</dd></div>
          <div><dt className="text-xs text-slate-500">Response deadline</dt><dd className="font-semibold">{formatBusinessDateTime(draft.version.response_deadline, draft.business_timezone).replace("T", " ")} · {draft.business_timezone}</dd></div>
          <div><dt className="text-xs text-slate-500">Requirements</dt><dd className="font-semibold">{draft.line_items.length} items · {draft.questionnaire.filter((question) => question.mandatory).length} mandatory questions</dd></div>
        </dl>
        <div className="space-y-2 rounded-lg border border-slate-200 p-3 text-sm">
          <p className="font-semibold text-slate-900">Supplier-facing content</p>
          <p className="whitespace-pre-wrap break-words">{draft.event.objective}</p>
          <p className="whitespace-pre-wrap break-words">{draft.version.commercial_terms}</p>
        </div>
        {draft.draft_revision !== publicationReview && <p role="status" className="text-sm text-amber-800">The draft changed. Select Review &amp; publish again to confirm the latest version.</p>}
        <div className="flex flex-wrap gap-2">
          <Button type="button" size="sm" disabled={busy || saving || draft.draft_revision !== publicationReview || !!draft.missing_required_fields.length || !!draft.pending_assumptions.length} onClick={() => void publishDraft()}>Confirm publication</Button>
          <Button type="button" size="sm" variant="outline" disabled={saving} onClick={() => setPublicationReview(null)}>Cancel review</Button>
        </div>
      </Card>}

      {error && (
        <div role="alert" className="flex items-start justify-between gap-4 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          <span>{error}</span>
          {draftConflict ? (
            <button type="button" className="shrink-0 font-semibold" disabled={saving || busy}
              onClick={() => void reloadSavedDraft()}>Load saved draft</button>
          ) : (
            <button type="button" className="font-semibold" onClick={() => setError(null)}>Dismiss</button>
          )}
        </div>
      )}
      {notice && (
        <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {notice}
        </div>
      )}

      {draft.requirement_import && (
        <section aria-label="Requirement import report" className="rounded-lg border border-slate-200 bg-white px-4 py-3 text-sm">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="font-semibold text-slate-900">{draft.requirement_import.filename}</h2>
              <p className="mt-1 text-xs text-slate-600">
                {draft.requirement_import.detected_count} procurement rows · {draft.requirement_import.mapped_count} mapped · {draft.requirement_import.review_count} to review · {draft.requirement_import.failed_count} invalid · {draft.requirement_import.excluded_count} excluded · {draft.requirement_import.imported_count} saved on this import
              </p>
            </div>
            {!published && (draft.requirement_import.status === "requires_review" || draft.requirement_import.status === "failed") && (
              <Button type="button" variant="outline" size="sm" disabled={busy || saving || removingFile || !!stagedFile} onClick={() => {
                if (draft.requirement_import?.status === "failed" && draft.retry_message_id) void retryMessage();
                else fileInput.current?.click();
              }}>
                {draft.requirement_import.status === "failed" && draft.retry_message_id ? "Retry saved message" : "Attach corrected file"}
              </Button>
            )}
          </div>
          {(draft.requirement_import.status === "requires_review" || draft.requirement_import.status === "failed") && (
            <p role="status" className="mt-2 text-xs text-amber-800">No rows from this upload were saved. Review the source rows below before uploading again.</p>
          )}
          {draft.requirement_import.issues.map((issue) => <p key={issue} className="mt-1 text-xs text-amber-800">{issue}</p>)}
          {draft.requirement_import.rows.length > 0 && (
            <details className="mt-2 text-xs text-slate-700">
              <summary className="cursor-pointer font-semibold">Source row reconciliation</summary>
              <ul className="mt-2 max-h-52 space-y-1 overflow-auto">
                {[...draft.requirement_import.rows].sort((a, b) => {
                  const priority = { invalid: 0, requires_review: 0, mapped: 1, excluded: 2 };
                  return priority[a.status] - priority[b.status];
                }).map((row) => (
                  <li key={`${row.worksheet}:${row.row}`}>
                    <strong>{row.worksheet}!{row.row}</strong>{row.item_code && ` · ${row.item_code}`} · {row.status.replace("_", " ")}{row.reason && ` · ${row.reason}`}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </section>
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
            {!published && draft.messages.length === 0 && (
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
                  {!!item.attachments?.length && (
                    <ul aria-label="Submitted attachments" className="mt-2 space-y-1 text-xs">
                      {item.attachments.map((attachment) => (
                        <li key={attachment.id} className="flex items-center gap-1.5 rounded border border-white/40 px-2 py-1">
                          <FileSpreadsheet size={12} aria-hidden="true" /> {attachment.filename}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            ))}
            {publishedReviews.map((review, index) => (
              <div key={index} className="space-y-2 text-sm">
                <p className="ml-auto w-fit max-w-[92%] whitespace-pre-wrap rounded-2xl bg-indigo-600 px-4 py-3 text-white">{review.question}</p>
                <p className="max-w-[92%] whitespace-pre-wrap rounded-2xl border border-slate-200 bg-white px-4 py-3 text-slate-700">{review.answer}</p>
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
            {(draft.turn_feedback?.applied_fields.length || draft.retry_message_id) && (
              <div role="status" className="mb-3 space-y-2 rounded-lg border border-slate-200 px-3 py-2 text-xs text-slate-700">
                {!!draft.turn_feedback?.applied_fields.length && (
                  <p>Applied to the draft — {draft.turn_feedback.applied_fields.join(", ")}.</p>
                )}
                {!!draft.turn_feedback?.rejected_changes.length && (
                  <div>
                    <p className="font-semibold">AI output rejected</p>
                    <ul className="list-disc space-y-1 pl-4">
                      {draft.turn_feedback.rejected_changes.map((change) => (
                        <li key={change.field}>{change.label} — {change.reason}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {!!draft.retry_message_id && !draft.turn_feedback?.rejected_changes.length && (
                  <p>Pending — the saved buyer message has no completed AI reply.</p>
                )}
                {!!draft.retry_message_id && !published && (
                  <Button type="button" variant="outline" size="sm" onClick={() => void retryMessage()} disabled={busy || saving}>
                    Retry saved message
                  </Button>
                )}
              </div>
            )}
            <form onSubmit={sendMessage} className="rounded-xl border border-slate-200 bg-white p-2 shadow-sm focus-within:border-indigo-300 focus-within:ring-4 focus-within:ring-indigo-50">
              <textarea
                value={message}
                onChange={(event) => setMessage(event.target.value)}
                disabled={busy}
                maxLength={12000}
                rows={3}
                aria-label="Message the RFx co-pilot"
                placeholder={published ? "Ask about the issued RFx or supplier invitation status…" : "Describe a requirement, ask a question, or request a draft change…"}
                className="w-full resize-none border-0 bg-transparent px-2 py-1.5 text-sm text-slate-800 outline-none placeholder:text-slate-400 disabled:opacity-50"
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault();
                    event.currentTarget.form?.requestSubmit();
                  }
                }}
              />
              {stagedFile && (
                <div className="mx-1 mb-2 rounded border border-slate-200 p-2 text-xs text-slate-700" aria-label="Composer attachment">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="flex items-center gap-1.5 break-all">
                      <FileSpreadsheet size={14} aria-hidden="true" />
                      {stagedFile.status === "uploaded" ? stagedFile.attachment.filename : stagedFile.file.name}
                    </span>
                    <div className="flex items-center gap-2">
                      <span role="status">
                        {stagedFile.status === "uploading" && `Uploading ${stagedFile.progress}%`}
                        {stagedFile.status === "uploaded" && "Uploaded"}
                        {stagedFile.status === "failed" && "Upload failed"}
                      </span>
                      {stagedFile.status === "failed" && (
                        <Button type="button" variant="outline" size="sm" onClick={() => void uploadAttachment(stagedFile.file)}>Retry upload</Button>
                      )}
                      <Button type="button" variant="ghost" size="sm" onClick={() => void removeAttachment()}
                        disabled={stagedFile.status === "uploading" || removingFile || busy} aria-label="Remove attachment">
                        <Trash2 size={14} />
                      </Button>
                    </div>
                  </div>
                  {stagedFile.status === "uploading" && <progress aria-label="Attachment upload progress" value={stagedFile.progress} max={100} className="mt-2 w-full" />}
                  {stagedFile.status === "failed" && <p role="alert" className="mt-1 text-rose-700">{stagedFile.error}</p>}
                </div>
              )}
              <div className="flex items-center justify-between border-t border-slate-100 px-1 pt-2">
                <div className="flex items-center gap-1">
                  <input
                    ref={fileInput}
                    type="file"
                    accept=".xlsx,.csv"
                    aria-label="Upload requirement spreadsheet"
                    className="hidden"
                    onChange={(event) => void uploadAttachment(event.target.files?.[0])}
                  />
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    disabled={busy || saving || published || removingFile || !!stagedFile}
                    onClick={() => fileInput.current?.click()}
                  >
                    <FileSpreadsheet size={14} /> Attach XLSX or CSV
                  </Button>
                </div>
                <Button type="submit" size="sm" disabled={busy || saving || removingFile || (!!stagedFile && stagedFile.status !== "uploaded") || (!message.trim() && !stagedFile)} aria-label="Send message">
                  {busy ? <LoaderCircle size={15} className="animate-spin" /> : <Send size={14} />}
                  Send
                </Button>
              </div>
            </form>
            <p className="mt-2 px-1 text-[10px] leading-4 text-slate-400">
              {published ? "Read-only review. Questions and answers are visible until this page is closed or refreshed." : "AI suggestions remain unconfirmed until you approve them. Do not send sensitive supplier information."}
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
        response_deadline: values.response_deadline !== formatBusinessDateTime(
          draft.version.response_deadline,
          draft.business_timezone,
        ) ? values.response_deadline || null : undefined,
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
  function change(index: number, field: Exclude<keyof DraftLine, "source_reference">, value: string) {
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
          <p className="mt-2 text-xs text-slate-500">No line items yet. Describe your requirements or import an XLSX or CSV file.</p>
        </div>
      ) : (
        <div className="space-y-3">
          {lines.map((line, index) => (
            <div key={`${line.line_code}-${index}`} className="rounded-xl border border-slate-200 p-4">
              <div className="mb-3 flex items-center justify-between">
                <div>
                  <div className="text-xs font-bold text-slate-800">{line.line_code || `Line ${index + 1}`}</div>
                  {line.source_reference && (
                    <p className="mt-1 text-[10px] text-slate-500">
                      {line.source_reference.filename} · {line.source_reference.worksheet}!{line.source_reference.row}
                    </p>
                  )}
                </div>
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
      <Button type="button" disabled={busy} onClick={() => void onSave({
        line_items: lines.map(({ source_reference: _source, ...line }) => line),
      }, "Line items saved.")}>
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
  const [notes, setNotes] = useState(draft.version.buyer_private_notes ?? "");
  const [unresolved, setUnresolved] = useState(draft.version.unresolved_requirements?.join("\n") ?? "");
  const [basis, setBasis] = useState(draft.version.procurement_basis ?? null);
  useEffect(() => {
    setTerms(draft.version.commercial_terms);
    setCurrency(draft.version.base_currency);
    setNotes(draft.version.buyer_private_notes ?? "");
    setUnresolved(draft.version.unresolved_requirements?.join("\n") ?? "");
    setBasis(draft.version.procurement_basis ?? null);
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
      <TextField label="Supplier commercial terms *" value={terms} onChange={setTerms} placeholder="Payment, taxes, freight, validity, delivery, and other commercial rules…" multiline source={draft.field_provenance.commercial_terms?.source} />
      <TextField label="Buyer-only notes" value={notes} onChange={setNotes} placeholder="Internal budget and negotiation information. Excluded from invitations and attachments." multiline source={draft.field_provenance.buyer_private_notes?.source} />
      <TextField label="Unresolved requirements" value={unresolved} onChange={setUnresolved} placeholder="One requirement per line. Remove each after you resolve it in the draft." multiline />
      <fieldset className="space-y-3 rounded-lg border border-slate-200 p-3 text-sm">
        <legend className="px-1 font-semibold text-slate-900">Quotation quantity basis</legend>
        <label className="block space-y-1">Quantity period
          <select className="block rounded-lg border border-slate-200 p-2" value={basis?.quantity_period ?? ""} onChange={(event) => {
            const period = event.target.value as ProcurementBasis["quantity_period"] | "";
            setBasis(period ? { contract_months: null, broader_annual_quantity: null, quantities_are_estimates: false, allocations: [], ...basis,
              quantity_period: period, ...(period === "annual" ? {} : { broader_annual_quantity: null }) } : null);
          }}><option value="">Unspecified</option><option value="annual">Annual</option><option value="contract">Contract period</option><option value="one_time">One-time</option></select>
        </label>
        {basis && <>
          <label className="block">Contract duration (months)
            <input type="number" min={1} max={600} className="ml-2 w-24 rounded-lg border border-slate-200 p-2" value={basis.contract_months ?? ""} onChange={(event) => setBasis({ ...basis, contract_months: event.target.value ? event.target.valueAsNumber : null })} />
          </label>
          {basis.quantity_period === "annual" && <label className="block">Broader annual demand (buyer-only)
            <input type="number" min={0} step="any" className="ml-2 w-32 rounded-lg border border-slate-200 p-2" value={basis.broader_annual_quantity ?? ""} onChange={(event) => setBasis({ ...basis, broader_annual_quantity: event.target.value || null })} />
          </label>}
          <label className="flex items-center gap-2"><input type="checkbox" checked={basis.quantities_are_estimates} onChange={(event) => setBasis({ ...basis, quantities_are_estimates: event.target.checked })} />Quantities are estimates</label>
          {basis.allocations.map((allocation, index) => <div key={index} className="flex flex-wrap gap-2">
            <input aria-label={`Warehouse ${index + 1}`} className="min-w-32 flex-1 rounded-lg border border-slate-200 p-2" value={allocation.location} onChange={(event) => setBasis({ ...basis, allocations: basis.allocations.map((row, position) => position === index ? { ...row, location: event.target.value } : row) })} />
            <input aria-label={`Allocation ${index + 1} percent`} type="number" min={0} max={100} step="any" className="w-24 rounded-lg border border-slate-200 p-2" value={allocation.percent} onChange={(event) => setBasis({ ...basis, allocations: basis.allocations.map((row, position) => position === index ? { ...row, percent: event.target.value } : row) })} />
            <Button type="button" size="sm" variant="ghost" aria-label={`Remove allocation ${index + 1}`} onClick={() => setBasis({ ...basis, allocations: basis.allocations.filter((_, position) => position !== index) })}><Trash2 size={14} /></Button>
          </div>)}
          <Button type="button" size="sm" variant="outline" onClick={() => setBasis({ ...basis, allocations: [...basis.allocations, { location: "", percent: "" }] })}>Add delivery allocation</Button>
        </>}
      </fieldset>
      <Button type="button" disabled={busy} onClick={() => void onSave({ commercial_terms: terms, base_currency: currency, buyer_private_notes: notes,
        procurement_basis: basis, unresolved_requirements: unresolved.split("\n").map((row) => row.trim()).filter(Boolean) }, "Commercial terms saved.")}>
        <Check size={14} /> Save terms
      </Button>
      <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-[11px] leading-5 text-slate-500">
        Any AI-generated term is visibly marked as an unconfirmed assumption until you approve it.
      </div>
    </section>
  );
}
