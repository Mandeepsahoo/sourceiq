import { useEffect, useState, type FormEvent } from "react";
import { Bot, LoaderCircle, Send } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { distributionApi, type ComparisonSnapshotRead } from "@/lib/distribution-api";

type Turn = { id: string; role: "user" | "assistant"; content: string; status: string; created_at: string; tool_result?: Record<string, unknown> | null };
type Conversation = { id: string; comparison_snapshot_id: string; created_at: string; messages: Turn[] };

export function ProcurementAnalyst({ eventId, versionId, snapshot }: { eventId: string; versionId: string; snapshot: ComparisonSnapshotRead }) {
  const [conversation, setConversation] = useState<Conversation>();
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    setConversation(undefined); setError("");
    distributionApi.analystConversations(eventId, versionId, snapshot.snapshot_id)
      .then(async (rows) => {
        const value = rows[0] ?? await distributionApi.createAnalystConversation(eventId, versionId, snapshot.snapshot_id);
        if (active) setConversation(value);
      })
      .catch((issue: Error) => { if (active) setError(issue.message); });
    return () => { active = false; };
  }, [eventId, versionId, snapshot.snapshot_id]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!conversation || !question.trim()) return;
    setBusy(true); setError("");
    try {
      const result = await distributionApi.askAnalyst(eventId, versionId, conversation.id, question.trim());
      setConversation({ ...conversation, messages: [...conversation.messages, { id: crypto.randomUUID(), role: "user", content: question.trim(), status: "completed", created_at: new Date().toISOString() }, result.message] });
      setQuestion("");
    } catch (issue) { setError(issue instanceof Error ? issue.message : "The analyst could not answer. Your question may have been saved; retry safely."); }
    finally { setBusy(false); }
  }
  return <Card className="space-y-4 p-5" aria-label="Procurement analyst">
    <div><h2 className="flex items-center gap-2 font-semibold"><Bot size={17} /> Ask about this comparison</h2><p className="mt-1 text-xs text-slate-600">Answers are grounded in pinned snapshot <span className="font-mono">{snapshot.fingerprint.slice(0, 12)}</span>. The analyst cannot change supplier data or calculate outside the comparison service.</p></div>
    {error && <p role="alert" className="rounded border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</p>}
    <div className="max-h-80 space-y-3 overflow-y-auto" aria-live="polite">
      {!conversation && !error && <p className="text-sm text-slate-500">Preparing a snapshot-scoped conversation…</p>}
      {conversation?.messages.map((turn) => <div key={turn.id} className={`rounded-lg p-3 text-sm ${turn.role === "assistant" ? "bg-indigo-50 text-slate-800" : "ml-8 bg-slate-100 text-slate-800"}`}><p className="whitespace-pre-wrap">{turn.content}</p>{turn.status !== "completed" && <span className="mt-1 block text-xs text-amber-800">{turn.status}</span>}{turn.role === "assistant" && turn.tool_result && <details className="mt-2"><summary className="cursor-pointer text-xs font-semibold text-indigo-800">Inspect deterministic data and lineage used</summary><pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap break-all rounded bg-white p-2 text-[10px]">{JSON.stringify(turn.tool_result, null, 2)}</pre></details>}</div>)}
    </div>
    <form onSubmit={(event) => void submit(event)} className="flex gap-2">
      <input className="min-w-0 flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm" value={question} maxLength={2000} onChange={(event) => setQuestion(event.target.value)} placeholder="Compare eligible offers for CTN-001…" aria-label="Question for procurement analyst" />
      <Button type="submit" disabled={busy || !conversation || !question.trim()}>{busy ? <LoaderCircle size={15} className="animate-spin" /> : <Send size={15} />} Ask</Button>
    </form>
  </Card>;
}
