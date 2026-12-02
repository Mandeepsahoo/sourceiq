import { ArrowUpRight, Inbox, Paperclip } from "lucide-react";
import { Link } from "react-router-dom";
import { Card } from "@/components/ui/card";
import { cn } from "@/lib/cn";
import type { SupplierMessage } from "@/lib/distribution-api";

export const fieldClass = "w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500";
export const messageUrl = (event: string, message: string) => `/events/${event}/distribution/messages/${message}`;

export function timeLabel(value: string | null) {
  return value ? new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" }).format(new Date(value)) + " IST" : "—";
}

const labels: Record<string, string> = {
  awaiting_response: "Awaiting response",
  awaiting_extraction: "Awaiting extraction",
  needs_association: "Needs association",
  simulated_dispatch: "Simulated dispatch",
};

export function statusLabel(status: string) {
  return labels[status] ?? status.replaceAll("_", " ").replace(/^./, (letter) => letter.toUpperCase());
}

export function MailBadge({ children, color = "slate" }: { children: string; color?: "slate" | "amber" | "indigo" | "green" }) {
  const colors = { slate: "bg-slate-100 text-slate-600", amber: "bg-amber-50 text-amber-800", indigo: "bg-indigo-50 text-indigo-700", green: "bg-emerald-50 text-emerald-700" };
  return <span className={cn("inline-flex rounded-full px-2.5 py-1 text-[11px] font-semibold", colors[color])}>{children}</span>;
}

export function MailNotice({ text, error = false }: { text: string; error?: boolean }) {
  return <div role={error ? "alert" : "status"} className={cn("rounded-xl border px-4 py-3 text-sm", error ? "border-rose-200 bg-rose-50 text-rose-800" : "border-indigo-100 bg-indigo-50/75 text-indigo-800")}>{text}</div>;
}

export function MessageTable({ messages, empty }: { messages: SupplierMessage[]; empty: string }) {
  if (!messages.length) return <Card className="flex flex-col items-center gap-3 p-9 text-center text-sm text-slate-500"><Inbox size={27} className="text-slate-400" />{empty}</Card>;
  return (
    <Card className="overflow-x-auto">
      <table className="w-full min-w-[750px] text-left text-sm">
        <thead className="bg-slate-50 text-xs text-slate-500">
          <tr>{["Message", "Supplier", "RFx version", "Status", "Files", "Recorded"].map((name) => <th key={name} scope="col" className="px-4 py-3 font-semibold">{name}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {messages.map((message) => (
            <tr key={message.id} className="hover:bg-slate-50/70">
              <td className="max-w-[360px] px-4 py-3">
                <Link to={messageUrl(message.event_id, message.id)} className="inline-flex items-start gap-1.5 break-words font-semibold text-indigo-700 hover:underline">
                  {message.subject} <ArrowUpRight size={13} className="mt-0.5 shrink-0" />
                </Link>
                <p className="mt-0.5 break-words text-xs text-slate-500">{message.direction === "outbound" ? message.recipient : message.sender}</p>
              </td>
              <td className="px-4 py-3">{message.vendor_name ?? "Unmatched"}</td>
              <td className="px-4 py-3 text-slate-600">v{message.version_number}{message.revision_number !== null && <div className="text-xs">Quote #{message.revision_number}</div>}</td>
              <td className="px-4 py-3"><div className="flex flex-wrap gap-1">
                <MailBadge color={message.vendor_id ? "indigo" : "amber"}>{statusLabel(message.processing_status)}</MailBadge>
                {message.late && <MailBadge color="amber">Late</MailBadge>}
                {message.older_version && <MailBadge>Earlier RFx version</MailBadge>}
              </div></td>
              <td className="px-4 py-3 text-slate-600"><span className="inline-flex items-center gap-1"><Paperclip size={13} />{message.document_count}</span></td>
              <td className="px-4 py-3 text-xs text-slate-600">{timeLabel(message.created_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}
