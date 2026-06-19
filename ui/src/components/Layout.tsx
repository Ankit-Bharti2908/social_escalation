import { useQueryClient } from "@tanstack/react-query";
import { Activity, ClipboardCheck, Flame, KeyRound, LayoutDashboard, Plus, RadioTower, RotateCcw, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { NavLink } from "react-router-dom";
import { useQueue, useSummary } from "../api/client";
import NewComplaintModal from "./NewComplaintModal";

const NAV = [
  { to: "/dashboard", label: "Worklist", icon: LayoutDashboard },
  { to: "/trends", label: "Trends", icon: Flame },
  { to: "/classification", label: "Classification", icon: ClipboardCheck },
  { to: "/resolve", label: "Resolve", icon: KeyRound },
  { to: "/review", label: "Reviewer", icon: ShieldCheck },
  { to: "/analytics", label: "Analytics", icon: Activity },
];

export default function Layout({ children }: { children: React.ReactNode }) {
  const qc = useQueryClient();
  const { data: queue } = useQueue();
  const { data: summary } = useSummary();
  const [showNew, setShowNew] = useState(false);

  const cases = queue?.cases ?? [];
  const awaiting = cases.filter((c) => c.status === "awaiting_review").length;
  const awaitingId = cases.filter((c) => c.status === "awaiting_identifier").length;
  const badgeCount: Record<string, number> = { "/review": awaiting, "/resolve": awaitingId };

  async function reset() {
    if (!confirm("Clear all cases, trends and engagement history?")) return;
    await fetch("/api/reset", { method: "POST" });
    qc.invalidateQueries();
  }

  return (
    <div className="grid min-h-screen grid-cols-[240px_1fr]">
      <aside className="flex flex-col gap-6 border-r border-ink-800 bg-ink-900/40 px-4 py-6">
        <div className="flex items-center gap-2.5 px-2">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-500/15 ring-1 ring-indigo-500/30">
            <RadioTower className="h-5 w-5 text-indigo-300" />
          </div>
          <div className="leading-tight">
            <div className="text-sm font-bold text-slate-100">Sentinel</div>
            <div className="text-[11px] text-slate-500">ORM escalation desk</div>
          </div>
        </div>

        <button onClick={() => setShowNew(true)} className="btn-primary justify-center">
          <Plus className="h-4 w-4" /> New complaint
        </button>

        <nav className="flex flex-col gap-1">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition ${
                  isActive
                    ? "bg-indigo-500/15 text-indigo-200 ring-1 ring-indigo-500/25"
                    : "text-slate-400 hover:bg-ink-800/70 hover:text-slate-200"
                }`
              }
            >
              <Icon className="h-[18px] w-[18px]" />
              {label}
              {badgeCount[to] > 0 && (
                <span className="ml-auto rounded-md bg-amber-500/20 px-1.5 py-0.5 text-[11px] font-semibold text-amber-300">
                  {badgeCount[to]}
                </span>
              )}
            </NavLink>
          ))}
        </nav>

        <div className="mt-auto space-y-2 rounded-xl border border-ink-800 bg-ink-900/50 p-3 text-[11px] text-slate-500">
          <div className="flex justify-between"><span>Active worklist</span><span className="tabular-nums text-slate-200">{summary?.active ?? 0}</span></div>
          <div className="flex justify-between"><span>High priority</span><span className="tabular-nums text-orange-300">{summary?.high_priority ?? 0}</span></div>
          <div className="flex justify-between"><span>Trending</span><span className="tabular-nums text-rose-300">{summary?.trending ?? 0}</span></div>
          <div className="flex justify-between"><span>Open trends</span><span className="tabular-nums text-slate-300">{summary?.clusters ?? 0}</span></div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-col">
        <header className="flex items-center justify-between border-b border-ink-800 bg-ink-950/60 px-6 py-3.5 backdrop-blur">
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <span className="relative flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400/60" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" />
            </span>
            Live · auto-refresh 4s
          </div>
          <div className="flex items-center gap-2">
            <button onClick={reset} className="btn-ghost"><RotateCcw className="h-4 w-4" /> Reset</button>
            <button onClick={() => setShowNew(true)} className="btn-primary"><Plus className="h-4 w-4" /> New complaint</button>
          </div>
        </header>
        <main className="min-w-0 flex-1 overflow-y-auto px-6 py-6">{children}</main>
      </div>

      {showNew && <NewComplaintModal onClose={() => setShowNew(false)} />}
    </div>
  );
}
