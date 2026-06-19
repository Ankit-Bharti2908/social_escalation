import { Flame, Loader2, TrendingUp } from "lucide-react";

export const STATUS_META: Record<string, { label: string; cls: string }> = {
  new: { label: "New", cls: "text-slate-300 border-slate-600/40 bg-slate-600/10" },
  triaged: { label: "Triaged", cls: "text-sky-300 border-sky-500/30 bg-sky-500/10" },
  investigating: { label: "Investigating", cls: "text-violet-300 border-violet-500/30 bg-violet-500/10" },
  auto_posted: { label: "Auto-posted", cls: "text-emerald-300 border-emerald-500/30 bg-emerald-500/10" },
  awaiting_review: { label: "Awaiting review", cls: "text-amber-300 border-amber-500/30 bg-amber-500/10" },
  awaiting_identifier: { label: "Awaiting ID", cls: "text-cyan-300 border-cyan-500/30 bg-cyan-500/10" },
  human_approved: { label: "Approved", cls: "text-emerald-300 border-emerald-500/30 bg-emerald-500/10" },
  rejected: { label: "Rejected", cls: "text-rose-300 border-rose-500/30 bg-rose-500/10" },
  dismissed: { label: "Dismissed", cls: "text-slate-400 border-slate-600/40 bg-slate-600/10" },
  grievance_open: { label: "Grievance open", cls: "text-fuchsia-300 border-fuchsia-500/30 bg-fuchsia-500/10" },
  grievance_closed: { label: "Grievance closed", cls: "text-fuchsia-300 border-fuchsia-500/30 bg-fuchsia-500/10" },
};

const ROUTE_META: Record<string, { label: string; cls: string }> = {
  auto_post: { label: "Auto-post", cls: "text-emerald-300 border-emerald-500/30 bg-emerald-500/10" },
  escalate: { label: "Escalate", cls: "text-rose-300 border-rose-500/30 bg-rose-500/10" },
  re_investigate: { label: "Re-investigate", cls: "text-amber-300 border-amber-500/30 bg-amber-500/10" },
};

const PLATFORM_LABEL: Record<string, string> = {
  twitter: "X / Twitter", instagram: "Instagram", facebook: "Facebook", youtube: "YouTube",
  reddit: "Reddit", linkedin: "LinkedIn", app_store: "App Store", play_store: "Play Store",
};

export function StatusBadge({ status }: { status?: string }) {
  const m = STATUS_META[status ?? ""] ?? { label: status ?? "—", cls: "text-slate-300 border-slate-600/40 bg-slate-600/10" };
  return <span className={`chip ${m.cls}`}>{m.label}</span>;
}

export function RouteBadge({ route }: { route?: string }) {
  if (!route) return null;
  const m = ROUTE_META[route] ?? { label: route, cls: "text-slate-300 border-slate-600/40 bg-slate-600/10" };
  return <span className={`chip ${m.cls}`}>{m.label}</span>;
}

export function Chip({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <span className={`chip text-slate-300 border-ink-700 bg-ink-850 ${className}`}>{children}</span>;
}

export function SeverityDot({ severity }: { severity?: number }) {
  const s = severity ?? 0;
  const color = s >= 5 ? "bg-rose-500" : s === 4 ? "bg-orange-500" : s === 3 ? "bg-amber-500" : s <= 2 && s > 0 ? "bg-emerald-500" : "bg-slate-600";
  return (
    <span className="inline-flex items-center gap-1.5" title={`Severity ${s || "—"}`}>
      <span className={`h-2.5 w-2.5 rounded-full ${color}`} />
      <span className="text-xs tabular-nums text-slate-400">S{s || "—"}</span>
    </span>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 text-slate-400">
      <Loader2 className="h-4 w-4 animate-spin" />
      {label && <span className="text-sm">{label}</span>}
    </div>
  );
}

export function PlatformChip({ source }: { source?: string }) {
  const label = PLATFORM_LABEL[source ?? ""] ?? (source ?? "—").replace(/_/g, " ");
  return <span className="chip border-ink-700 bg-ink-850 text-slate-300 capitalize">{label}</span>;
}
export const SourceChip = PlatformChip; // back-compat alias

// ── priority ──────────────────────────────────────────────────────────────
export function priorityBand(v: number): { label: string; text: string; bar: string } {
  if (v >= 75) return { label: "Critical", text: "text-rose-300", bar: "bg-rose-500" };
  if (v >= 60) return { label: "High", text: "text-orange-300", bar: "bg-orange-500" };
  if (v >= 40) return { label: "Medium", text: "text-amber-300", bar: "bg-amber-500" };
  if (v >= 20) return { label: "Low", text: "text-sky-300", bar: "bg-sky-500" };
  return { label: "Minimal", text: "text-slate-400", bar: "bg-slate-600" };
}

export function PriorityBar({ value, width = 64 }: { value?: number; width?: number }) {
  const v = Math.round(value ?? 0);
  const b = priorityBand(v);
  return (
    <div className="flex items-center gap-2" title={`Priority ${v} · ${b.label}`}>
      <div className="h-1.5 overflow-hidden rounded-full bg-ink-800" style={{ width }}>
        <div className={`h-full rounded-full ${b.bar}`} style={{ width: `${v}%` }} />
      </div>
      <span className={`w-7 text-right text-xs font-bold tabular-nums ${b.text}`}>{v}</span>
    </div>
  );
}

export function PriorityPill({ value }: { value?: number }) {
  const v = Math.round(value ?? 0);
  const b = priorityBand(v);
  return <span className={`chip border-current/30 bg-current/10 ${b.text}`}>{b.label} · {v}</span>;
}

export function TrendingBadge({ trending, virality }: { trending?: number | boolean; virality?: number }) {
  if (!trending) return null;
  return (
    <span className="chip border-orange-500/30 bg-orange-500/10 text-orange-300" title={`Virality ${Math.round((virality ?? 0) * 100)}%`}>
      <Flame className="h-3 w-3" /> Trending
    </span>
  );
}

export function ViralityMeter({ value }: { value?: number }) {
  const v = Math.round((value ?? 0) * 100);
  const color = v >= 60 ? "bg-orange-500" : v >= 30 ? "bg-amber-500" : "bg-sky-500";
  return (
    <div className="flex items-center gap-2" title={`Virality ${v}%`}>
      <TrendingUp className="h-3.5 w-3.5 text-slate-500" />
      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-ink-800">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${v}%` }} />
      </div>
      <span className="w-8 text-right text-xs tabular-nums text-slate-400">{v}%</span>
    </div>
  );
}

export function MetricCard({
  label, value, sub, accent, icon: Icon,
}: { label: string; value: React.ReactNode; sub?: string; accent?: string; icon?: any }) {
  return (
    <div className="card p-4">
      <div className="flex items-center justify-between">
        <div className="text-[11px] uppercase tracking-wide text-slate-500">{label}</div>
        {Icon && <Icon className="h-4 w-4 text-slate-600" />}
      </div>
      <div className={`mt-1 text-2xl font-bold tabular-nums ${accent ?? "text-slate-100"}`}>{value}</div>
      {sub && <div className="mt-0.5 text-xs text-slate-500">{sub}</div>}
    </div>
  );
}

export function ConfidenceBar({ c }: { c?: { sop_adherence_certainty: number; evidence_completeness: number; identity_certainty: number; llm_self_confidence: number; composite: number } }) {
  if (!c) return null;
  const parts = [
    { k: "SOP adherence ×0.45", v: c.sop_adherence_certainty * 0.45, cls: "bg-indigo-500" },
    { k: "Evidence ×0.25", v: c.evidence_completeness * 0.25, cls: "bg-sky-500" },
    { k: "Identity ×0.15", v: c.identity_certainty * 0.15, cls: "bg-emerald-500" },
    { k: "LLM (capped) ×0.15", v: c.llm_self_confidence * 0.15, cls: "bg-amber-500" },
  ];
  return (
    <div>
      <div className="mb-2 flex h-3 overflow-hidden rounded-full bg-ink-800">
        {parts.map((p) => (
          <div key={p.k} className={p.cls} style={{ width: `${p.v * 100}%` }} title={`${p.k}: ${(p.v * 100).toFixed(0)}%`} />
        ))}
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-400">
        {parts.map((p) => (
          <span key={p.k} className="inline-flex items-center gap-1.5">
            <span className={`h-2 w-2 rounded-sm ${p.cls}`} />
            {p.k}
          </span>
        ))}
      </div>
    </div>
  );
}

export function EmptyState({ title, hint, children }: { title: string; hint?: string; children?: React.ReactNode }) {
  return (
    <div className="card flex flex-col items-center justify-center gap-2 px-6 py-16 text-center">
      <p className="text-sm font-semibold text-slate-300">{title}</p>
      {hint && <p className="max-w-sm text-xs text-slate-500">{hint}</p>}
      {children}
    </div>
  );
}

export const pct = (n?: number) => `${Math.round((n ?? 0) * 100)}%`;

export function fmtNum(n?: number): string {
  const v = n ?? 0;
  if (Math.abs(v) >= 1e9) return (v / 1e9).toFixed(1).replace(/\.0$/, "") + "B";
  if (Math.abs(v) >= 1e6) return (v / 1e6).toFixed(1).replace(/\.0$/, "") + "M";
  if (Math.abs(v) >= 1e3) return (v / 1e3).toFixed(1).replace(/\.0$/, "") + "k";
  return String(Math.round(v));
}

export const fmtTime = (ts?: string) => (ts ? new Date(ts).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "");
export const fmtDateTime = (ts?: string) =>
  ts ? new Date(ts).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "—";
