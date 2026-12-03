import {
  ArrowUpRight,
  Boxes,
  ChartNoAxesCombined,
  ChevronDown,
  CircleHelp,
  FilePlus2,
  Files,
  LayoutDashboard,
  Settings2,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useEffect, useState } from "react";
import { sourceIqApi } from "@/lib/api";
import { cn } from "@/lib/cn";

const mainNavigation = [
  { label: "Sourcing events", to: "/", icon: LayoutDashboard },
  { label: "Create RFx", to: "/events/new", icon: FilePlus2 },
  { label: "Supplier responses", to: "/responses", icon: Files },
];

const workflowNavigation = [
  { label: "Compare bids", to: "/workflow/comparison", icon: ChartNoAxesCombined },
  { label: "Analyst", to: "/workflow/analyst", icon: Sparkles },
  { label: "Award scenarios", to: "/workflow/awards", icon: ShieldCheck },
];

function ConnectionStatus() {
  const [connected, setConnected] = useState<boolean | null>(null);

  useEffect(() => {
    let active = true;
    sourceIqApi
      .getHealth()
      .then(() => active && setConnected(true))
      .catch(() => active && setConnected(false));
    return () => {
      active = false;
    };
  }, []);

  const label = connected === null ? "Checking API" : connected ? "API connected" : "API offline";
  return (
    <div className="flex items-center gap-2 rounded-full border border-border bg-white px-3 py-1.5 text-xs font-medium text-slate-600">
      <span
        className={cn(
          "h-2 w-2 rounded-full",
          connected === null ? "animate-pulse bg-amber-400" : connected ? "bg-emerald-500" : "bg-rose-500",
        )}
      />
      {label}
    </div>
  );
}

export function AppShell() {
  const location = useLocation();
  const pageTitle = location.pathname.startsWith("/workflow/") ? "Sourcing workflow"
    : location.pathname.includes("/distribution") ? "RFx distribution"
    : location.pathname.startsWith("/responses") ? "Supplier responses"
    : location.pathname.startsWith("/events/") ? "RFx co-pilot" : "Sourcing events";

  return (
    <div className="min-h-screen bg-background text-foreground">
      <aside className="fixed inset-y-0 left-0 z-20 hidden w-[252px] flex-col border-r border-slate-200/80 bg-white lg:flex">
        <div className="flex h-[76px] items-center gap-3 border-b border-slate-100 px-6">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-primary text-white shadow-sm">
            <Boxes size={19} strokeWidth={2.2} />
          </div>
          <div>
            <div className="text-[17px] font-bold tracking-tight text-slate-900">sourceiq</div>
            <div className="text-[10px] font-semibold uppercase tracking-[0.18em] text-slate-400">
              sourcing workspace
            </div>
          </div>
        </div>

        <div className="px-4 pt-7">
          <div className="mb-3 px-3 text-[10px] font-bold uppercase tracking-[0.16em] text-slate-400">
            Workspace
          </div>
          <nav aria-label="Main navigation" className="space-y-1">
            {mainNavigation.map(({ label, to, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === "/"}
                className={({ isActive }) =>
                  cn(
                    "flex h-10 items-center gap-3 rounded-lg px-3 text-[13px] font-medium transition",
                    isActive
                      ? "bg-indigo-50 text-indigo-700"
                      : "text-slate-600 hover:bg-slate-50 hover:text-slate-900",
                  )
                }
              >
                <Icon size={17} strokeWidth={1.9} />
                <span>{label}</span>
                {to === "/events/new" && <ArrowUpRight className="ml-auto" size={14} />}
              </NavLink>
            ))}
          </nav>
        </div>

        <div className="px-4 pt-8">
          <div className="mb-3 px-3 text-[10px] font-bold uppercase tracking-[0.16em] text-slate-400">
            Sourcing workflow
          </div>
          <nav aria-label="Sourcing workflow" className="space-y-1">
            {workflowNavigation.map(({ label, to, icon: Icon }) => (
              <NavLink key={label} to={to} className={({ isActive }) => cn(
                "flex h-10 items-center gap-3 rounded-lg px-3 text-[13px] font-medium transition",
                isActive ? "bg-indigo-50 text-indigo-700" : "text-slate-600 hover:bg-slate-50 hover:text-slate-900",
              )}>
                <Icon size={17} strokeWidth={1.8} />
                <span>{label}</span>
              </NavLink>
            ))}
          </nav>
        </div>

        <div className="mt-auto p-4">
          <div className="rounded-xl border border-indigo-100 bg-gradient-to-br from-indigo-50 to-white p-4">
            <div className="mb-2 flex h-8 w-8 items-center justify-center rounded-lg bg-white text-indigo-600 shadow-sm">
              <Sparkles size={16} />
            </div>
            <div className="text-xs font-semibold text-slate-800">Built for better decisions</div>
            <p className="mt-1 text-[11px] leading-5 text-slate-500">
              Keep source evidence and buyer review at the center of every sourcing decision.
            </p>
            <a
              href="http://127.0.0.1:8000/docs"
              target="_blank"
              rel="noreferrer"
              className="mt-3 inline-flex items-center gap-1 text-[11px] font-semibold text-indigo-700 hover:text-indigo-800"
            >
              API documentation <ArrowUpRight size={12} />
            </a>
          </div>
          <div className="mt-4 flex items-center justify-between px-2 text-[11px] text-slate-400">
            <span>SourceIQ prototype</span>
            <span>v0.1</span>
          </div>
        </div>
      </aside>

      <div className="lg:pl-[252px]">
        <header className="sticky top-0 z-10 flex h-[76px] items-center justify-between border-b border-slate-200/80 bg-white/90 px-5 backdrop-blur-md sm:px-8">
          <div className="flex items-center gap-2 text-sm text-slate-400">
            <span className="hidden sm:inline">Workspace</span>
            <span className="hidden sm:inline">/</span>
            <span className="font-semibold text-slate-800">{pageTitle}</span>
          </div>
          <div className="flex items-center gap-3">
            <NavLink to="/responses" aria-label="Supplier responses" className="inline-flex items-center text-indigo-700 lg:hidden"><Files size={18} /></NavLink>
            <ConnectionStatus />
            <button
              className="hidden h-9 items-center gap-2 rounded-lg px-2 text-xs font-medium text-slate-500 hover:bg-slate-50 sm:flex"
              type="button"
              aria-label="Help and support"
            >
              <CircleHelp size={16} />
              Help
            </button>
            <div className="hidden h-7 w-px bg-slate-200 sm:block" />
            <button
              type="button"
              aria-label="Workspace settings"
              className="flex h-9 w-9 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-50"
            >
              <Settings2 size={17} />
            </button>
            <button
              type="button"
              className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white py-1.5 pl-1.5 pr-2.5 hover:bg-slate-50"
            >
              <span className="flex h-7 w-7 items-center justify-center rounded-md bg-emerald-100 text-[11px] font-bold text-emerald-800">
                CB
              </span>
              <span className="hidden text-left sm:block">
                <span className="block text-xs font-semibold text-slate-700">Category Buyer</span>
                <span className="block text-[10px] text-slate-400">Local workspace</span>
              </span>
              <ChevronDown size={14} className="hidden text-slate-400 sm:block" />
            </button>
          </div>
        </header>

        <main className="mx-auto min-h-[calc(100vh-76px)] max-w-[1440px] px-5 py-8 sm:px-8 lg:px-10">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
