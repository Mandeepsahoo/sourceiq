import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowRight, ChartNoAxesCombined, FileText, ShieldCheck, Sparkles } from "lucide-react";
import { sourceIqApi, type SourcingEvent } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

const workflows = {
  comparison: { title: "Compare bids", action: "Open comparison", icon: ChartNoAxesCombined, target: "" },
  analyst: { title: "Procurement analyst", action: "Open analyst", icon: Sparkles, target: "#analyst" },
  awards: { title: "Award scenarios", action: "Open award scenarios", icon: ShieldCheck, target: "#award-scenario" },
} as const;

export function WorkflowEntryPage() {
  const { area = "comparison" } = useParams();
  const workflow = workflows[area as keyof typeof workflows] ?? workflows.comparison;
  const Icon = workflow.icon;
  const [events, setEvents] = useState<SourcingEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    sourceIqApi.listEvents().then((rows) => { if (active) setEvents(rows); })
      .catch((reason: Error) => { if (active) setError(reason.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [area]);

  const published = events.filter((event) => event.has_published_rfx);
  const drafts = events.filter((event) => event.has_rfx && !event.has_published_rfx);

  return <div className="space-y-5">
    <div className="flex items-center gap-3">
      <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700"><Icon size={20} /></div>
      <div><h1 className="text-2xl font-bold tracking-tight text-slate-900">{workflow.title}</h1>
        <p className="mt-1 text-sm text-slate-500">Choose a published RFx to open its versioned comparison workspace.</p></div>
    </div>

    {error && <Card role="alert" className="border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">Published RFx records could not be loaded: {error}</Card>}
    {loading ? <Card className="p-5 text-sm text-slate-500">Loading published RFx events…</Card> : published.length > 0 ? (
      <div className="grid gap-3">
        {published.map((event) => <Card key={event.id} className="flex flex-wrap items-center justify-between gap-4 p-5">
          <div className="flex items-start gap-3"><FileText size={18} className="mt-0.5 text-emerald-700" />
            <div><h2 className="font-semibold text-slate-900">{event.title || "Untitled RFx"}</h2>
              <p className="mt-1 text-xs text-slate-500">Published RFx · open the latest issued version to review current data and blockers.</p></div>
          </div>
          <Link to={`/events/${event.id}/distribution?tab=comparison${workflow.target}`}>
            <Button size="sm">{workflow.action}<ArrowRight size={14} /></Button>
          </Link>
        </Card>)}
      </div>
    ) : !error ? (
      <Card className="space-y-4 p-6">
        <div><h2 className="font-semibold text-slate-900">Publish an RFx to continue</h2>
          <p className="mt-1 text-sm leading-6 text-slate-600">Comparison, analyst and award scenarios use an immutable published RFx version. Drafts are not available to these workspaces.</p></div>
        {drafts.length > 0 ? <div className="space-y-2">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Drafts needing publication</p>
          {drafts.map((event) => <div key={event.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 p-3">
            <span className="text-sm font-medium text-slate-800">{event.title || "Untitled RFx"}</span>
            <Link className="text-sm font-semibold text-indigo-700 hover:underline" to={`/events/${event.id}`}>Open draft and review blockers</Link>
          </div>)}
        </div> : <p className="text-sm text-slate-500">Create an RFx, complete its required fields, and publish it to enable this workflow.</p>}
      </Card>
    ) : null}
  </div>;
}
