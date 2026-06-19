import { AlertTriangle, Flame, Heart, Inbox, MessageCircle, Repeat2, ShieldAlert } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQueue, useSummary } from "../api/client";
import type { CaseRow } from "../types";
import {
  EmptyState, MetricCard, PlatformChip, PriorityBar, SeverityDot, Spinner,
  StatusBadge, TrendingBadge, ViralityMeter, fmtNum,
} from "../components/ui";

const FILTERS: { key: string; label: string; fn: (c: CaseRow) => boolean }[] = [
  { key: "active", label: "Active", fn: (c) => !c.resolved && !!c.workable },
  { key: "trending", label: "Trending", fn: (c) => !!c.trending },
  { key: "grievance", label: "Grievances", fn: (c) => !!c.is_grievance },
  { key: "awaiting", label: "Needs review", fn: (c) => c.status === "awaiting_review" || c.status === "awaiting_identifier" },
  { key: "all", label: "All", fn: () => true },
];

export default function Dashboard() {
  const [filter, setFilter] = useState("active");
  const { data, isLoading } = useQueue({ sort: "priority" });
  const { data: s } = useSummary();
  const nav = useNavigate();

  const f = FILTERS.find((x) => x.key === filter)!;
  const cases = (data?.cases ?? []).filter(f.fn);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-100">Priority worklist</h1>
          <p className="text-sm text-slate-500">Cases ranked by composite priority — severity, regulatory exposure, virality &amp; blast radius.</p>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <MetricCard label="Active worklist" value={s?.active ?? 0} icon={Inbox} />
        <MetricCard label="High priority" value={s?.high_priority ?? 0} accent="text-orange-300" sub="≥ 60 score" icon={AlertTriangle} />
        <MetricCard label="Trending now" value={s?.trending ?? 0} accent="text-rose-300" icon={Flame} />
        <MetricCard label="Grievances" value={s?.grievances ?? 0} accent="text-fuchsia-300" sub="regulatory" icon={ShieldAlert} />
        <MetricCard label="Total reach" value={fmtNum(s?.total_engagement)} sub="weighted interactions" />
        <MetricCard label="Reposted trends" value={s?.reposted_trends ?? 0} sub={`${s?.clusters ?? 0} clusters`} icon={Repeat2} />
      </div>

      <div className="flex gap-1 rounded-xl border border-ink-800 bg-ink-900/40 p-1">
        {FILTERS.map((x) => (
          <button key={x.key} onClick={() => setFilter(x.key)}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
              filter === x.key ? "bg-indigo-500/20 text-indigo-200" : "text-slate-400 hover:text-slate-200"}`}>
            {x.label}
          </button>
        ))}
      </div>

      {isLoading ? (
        <div className="card p-8"><Spinner label="Loading worklist…" /></div>
      ) : cases.length === 0 ? (
        <EmptyState title="Nothing here" hint="Log a social complaint with “New complaint” to start adjudicating and tracking it." />
      ) : (
        <div className="card divide-y divide-ink-800 overflow-hidden">
          {cases.map((c) => (
            <button key={c.case_id} onClick={() => nav(`/case/${c.case_id}`)}
              className="flex w-full items-center gap-4 px-4 py-3 text-left transition hover:bg-ink-850/50">
              <div className="w-[88px] shrink-0"><PriorityBar value={c.priority} /></div>
              <SeverityDot severity={c.severity} />
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="truncate text-sm font-medium text-slate-200">{c.author || c.mention_id}</span>
                  <PlatformChip source={c.source} />
                  {c.is_grievance ? <span className="chip border-fuchsia-500/30 bg-fuchsia-500/10 text-fuchsia-300">grievance</span> : null}
                  <TrendingBadge trending={c.trending} virality={c.virality} />
                </div>
                <p className="mt-0.5 truncate text-xs text-slate-500">{c.summary || c.text}</p>
              </div>
              <div className="hidden shrink-0 items-center gap-3 text-[11px] tabular-nums text-slate-500 lg:flex">
                <span className="inline-flex items-center gap-1" title="likes"><Heart className="h-3 w-3" />{fmtNum(c.likes)}</span>
                <span className="inline-flex items-center gap-1" title="comments"><MessageCircle className="h-3 w-3" />{fmtNum(c.comments)}</span>
                <span className="inline-flex items-center gap-1" title="reshares"><Repeat2 className="h-3 w-3" />{fmtNum(c.shares)}</span>
              </div>
              <div className="hidden w-32 shrink-0 xl:block"><ViralityMeter value={c.virality} /></div>
              <div className="hidden shrink-0 items-center gap-2 md:flex">
                {c.issue_type && <span className="chip border-ink-700 bg-ink-850 text-slate-400">{c.issue_type.replace(/_/g, " ")}</span>}
                <StatusBadge status={c.status} />
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
