import { useState, type FormEvent } from "react";
import { ArrowLeft, ArrowRight, FilePlus2, Info, Layers3, PackageCheck } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { ApiError, sourceIqApi } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function CreateRfxPage() {
  const [title, setTitle] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const navigate = useNavigate();

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSaving(true);
    try {
      await sourceIqApi.createEvent(title);
      navigate("/");
    } catch (reason) {
      setError(
        reason instanceof ApiError
          ? reason.message
          : "The draft could not be saved. Please try again.",
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="mx-auto max-w-[900px] space-y-7">
      <Link to="/" className="inline-flex items-center gap-2 text-xs font-medium text-slate-500 hover:text-indigo-700">
        <ArrowLeft size={15} />
        Back to sourcing events
      </Link>

      <div>
        <div className="mb-2 inline-flex items-center gap-2 rounded-full border border-indigo-100 bg-white px-2.5 py-1 text-[11px] font-semibold text-indigo-700">
          <FilePlus2 size={13} />
          New sourcing event
        </div>
        <h1 className="text-[28px] font-bold tracking-tight text-slate-900 sm:text-[32px]">Create an RFx</h1>
        <p className="mt-1.5 text-sm text-slate-500">
          Start with a blank draft. You can add requirements and suppliers in a later workflow.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1fr_280px]">
        <Card>
          <CardHeader className="border-b border-slate-100">
            <CardTitle className="text-base">Event details</CardTitle>
            <p className="text-xs text-slate-500">Give this draft a name that your team will recognize.</p>
          </CardHeader>
          <CardContent className="pt-6">
            <form onSubmit={handleSubmit} className="space-y-6">
              <div>
                <label htmlFor="event-title" className="mb-2 block text-xs font-semibold text-slate-700">
                  RFx title <span className="text-rose-500">*</span>
                </label>
                <input
                  id="event-title"
                  autoFocus
                  maxLength={160}
                  required
                  value={title}
                  onChange={(event) => setTitle(event.target.value)}
                  placeholder="For example, Corrugated packaging procurement"
                  className="h-11 w-full rounded-lg border border-slate-200 bg-white px-3.5 text-sm text-slate-800 outline-none transition placeholder:text-slate-400 focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
                />
                <div className="mt-1.5 flex justify-between text-[10px] text-slate-400">
                  <span>Use a clear name for this sourcing event.</span>
                  <span>{title.length}/160</span>
                </div>
              </div>

              {error && (
                <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
                  <span className="font-semibold">Draft not saved.</span> {error}
                </div>
              )}

              <div className="flex flex-col-reverse justify-between gap-3 border-t border-slate-100 pt-5 sm:flex-row sm:items-center">
                <Link to="/">
                  <Button type="button" variant="ghost" className="w-full sm:w-auto">
                    Cancel
                  </Button>
                </Link>
                <Button type="submit" disabled={!title.trim() || saving} className="w-full sm:w-auto">
                  {saving ? "Saving draft…" : "Create draft RFx"}
                  {!saving && <ArrowRight size={15} />}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        <div className="space-y-4">
          <Card className="border-indigo-100 bg-indigo-50/60 shadow-none">
            <CardContent className="p-5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-white text-indigo-600 shadow-sm">
                <Info size={17} />
              </div>
              <h2 className="mt-4 text-sm font-semibold text-slate-900">A simple starting point</h2>
              <p className="mt-1.5 text-xs leading-5 text-slate-600">
                This creates an empty draft event only. No line items, suppliers, or commercial terms are assumed.
              </p>
            </CardContent>
          </Card>
          <Card className="shadow-none">
            <CardContent className="space-y-4 p-5">
              <div className="flex gap-3">
                <div className="mt-0.5 text-slate-400"><Layers3 size={16} /></div>
                <div>
                  <div className="text-xs font-semibold text-slate-700">Draft status</div>
                  <p className="mt-1 text-[11px] leading-5 text-slate-500">Saved locally and editable in future workflow phases.</p>
                </div>
              </div>
              <div className="flex gap-3">
                <div className="mt-0.5 text-slate-400"><PackageCheck size={16} /></div>
                <div>
                  <div className="text-xs font-semibold text-slate-700">No supplier data</div>
                  <p className="mt-1 text-[11px] leading-5 text-slate-500">Quotes and extracted results are not part of this foundation.</p>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
