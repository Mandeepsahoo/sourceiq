import { useCallback, useEffect, useState } from "react";
import { ArrowRight, FilePlus2, Inbox, RefreshCw, Search, SlidersHorizontal } from "lucide-react";
import { Link } from "react-router-dom";
import { ApiError, sourceIqApi, type SourcingEvent } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

function readableDate(value: string) {
  return new Intl.DateTimeFormat("en", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

export function EventsPage() {
  const [events, setEvents] = useState<SourcingEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadEvents = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setEvents(await sourceIqApi.listEvents());
    } catch (reason) {
      setError(
        reason instanceof ApiError
          ? reason.message
          : "Events could not be loaded. Please try again.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadEvents();
  }, [loadEvents]);

  return (
    <div className="space-y-7">
      <div className="flex flex-col justify-between gap-5 md:flex-row md:items-end">
        <div>
          <div className="mb-2 inline-flex items-center gap-2 rounded-full border border-indigo-100 bg-white px-2.5 py-1 text-[11px] font-semibold text-indigo-700">
            <span className="h-1.5 w-1.5 rounded-full bg-indigo-500" />
            Procurement workspace
          </div>
          <h1 className="text-[28px] font-bold tracking-tight text-slate-900 sm:text-[32px]">
            Sourcing events
          </h1>
          <p className="mt-1.5 text-sm text-slate-500">
            Create and manage your procurement events from one place.
          </p>
        </div>
        <Link to="/events/new">
          <Button className="w-full md:w-auto">
            <FilePlus2 size={16} />
            Create RFx
          </Button>
        </Link>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        {[
          { label: "Total events", value: loading ? "—" : String(events.length), note: "In this workspace" },
          { label: "In progress", value: "—", note: "Workflow not enabled yet" },
          { label: "Awaiting review", value: "—", note: "Workflow not enabled yet" },
        ].map((item) => (
          <Card key={item.label} className="p-5">
            <div className="text-xs font-medium text-slate-500">{item.label}</div>
            <div className="mt-3 flex items-end justify-between">
              <span className="text-[26px] font-bold tracking-tight text-slate-900">{item.value}</span>
              <span className="pb-1 text-[10px] text-slate-400">{item.note}</span>
            </div>
          </Card>
        ))}
      </div>

      <Card className="overflow-hidden">
        <div className="flex flex-col justify-between gap-4 border-b border-slate-100 px-5 py-4 sm:flex-row sm:items-center sm:px-6">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">All events</h2>
            <p className="mt-0.5 text-xs text-slate-500">Your sourcing activity and draft RFx events</p>
          </div>
          <div className="flex items-center gap-2">
            <label className="flex h-9 min-w-0 items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 text-slate-400 sm:w-56">
              <Search size={15} />
              <input
                aria-label="Search events"
                className="w-full bg-transparent text-xs text-slate-700 outline-none placeholder:text-slate-400"
                placeholder="Search events"
                disabled
              />
            </label>
            <Button variant="outline" size="icon" aria-label="Filters" disabled>
              <SlidersHorizontal size={15} />
            </Button>
            <Button variant="outline" size="icon" aria-label="Refresh events" onClick={() => void loadEvents()}>
              <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
            </Button>
          </div>
        </div>

        {error ? (
          <div role="alert" className="m-5 rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
            <div className="font-semibold">Unable to load sourcing events</div>
            <p className="mt-1 text-xs">{error}</p>
            <Button variant="outline" size="sm" className="mt-3 border-rose-200 bg-white" onClick={() => void loadEvents()}>
              Try again
            </Button>
          </div>
        ) : loading ? (
          <div className="space-y-3 p-6" aria-label="Loading events">
            <div className="h-4 w-40 animate-pulse rounded bg-slate-100" />
            <div className="h-20 animate-pulse rounded-lg bg-slate-50" />
          </div>
        ) : events.length === 0 ? (
          <div className="flex flex-col items-center px-6 py-16 text-center">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-indigo-100 bg-indigo-50 text-indigo-600">
              <Inbox size={24} strokeWidth={1.7} />
            </div>
            <h3 className="mt-5 text-base font-semibold text-slate-900">A clear start for better sourcing</h3>
            <p className="mt-2 max-w-md text-sm leading-6 text-slate-500">
              Your sourcing events will live here. Create a draft RFx to start organizing a procurement event.
            </p>
            <Link to="/events/new" className="mt-5">
              <Button>
                <FilePlus2 size={16} />
                Create your first RFx
                <ArrowRight size={15} />
              </Button>
            </Link>
            <div className="mt-5 rounded-lg bg-slate-50 px-3 py-2 text-[11px] text-slate-500">
              No suppliers or quotation data have been added.
            </div>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[620px] text-left text-sm">
              <thead className="bg-slate-50/70 text-[10px] font-semibold uppercase tracking-[0.1em] text-slate-400">
                <tr>
                  <th className="px-6 py-3">Event</th>
                  <th className="px-6 py-3">Status</th>
                  <th className="px-6 py-3">Created</th>
                  <th className="px-6 py-3 text-right"> </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {events.map((event) => (
                  <tr key={event.id} className="hover:bg-slate-50/60">
                    <td className="px-6 py-4 font-medium text-slate-800">{event.title || "Untitled RFx"}</td>
                    <td className="px-6 py-4">
                      <span className="rounded-full bg-slate-100 px-2.5 py-1 text-[11px] font-medium capitalize text-slate-600">
                        {event.status}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-xs text-slate-500">{readableDate(event.created_at)}</td>
                    <td className="space-x-3 px-6 py-4 text-right text-slate-400">
                      {event.has_published_rfx && <Link to={`/events/${event.id}/distribution`} className="inline-flex items-center gap-1.5 text-xs font-medium text-indigo-700 hover:underline">Distribution</Link>}
                      {event.has_rfx && (
                        <Link to={"/events/" + event.id} className="inline-flex items-center gap-1.5 text-xs font-medium text-indigo-700 hover:underline">
                          Open RFx <ArrowRight size={16} aria-hidden />
                        </Link>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <p className="text-center text-[11px] text-slate-400">
        Draft event records are stored in your local SourceIQ database.
      </p>
    </div>
  );
}
