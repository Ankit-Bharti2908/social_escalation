import { ArrowLeft, Repeat2 } from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";
import { useTrend } from "../api/client";
import {
  EmptyState, MetricCard, PlatformChip, PriorityBar, SeverityDot, Spinner,
  StatusBadge, TrendingBadge, ViralityMeter, fmtNum,
} from "../components/ui";

export default function TrendDetail() {
  const { id } = useParams();
  const { data, isLoading } = useTrend(id);
  const nav = useNavigate();

  if (isLoading || !data) return <div className="card p-8"><Spinner label="Loading trend…" /></div>;
  const c = data.cluster;
  const members = [...data.members].sort((a, b) => (b.priority ?? 0) - (a.priority ?? 0));

  return (
    <div className="space-y-5">
      <button onClick={() => nav("/trends")} className="btn-ghost"><ArrowLeft className="h-4 w-4" /> All trends</button>

      <div className="card p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-bold capitalize text-slate-100">{c.label || "—"}</h1>
            <p className="mt-0.5 flex items-center gap-2 text-xs text-slate-500">
              <span className="chip border-ink-700 bg-ink-850 text-slate-300"><Repeat2 className="h-3 w-3" /> {c.size} {c.size === 1 ? "post" : "reposts"}</span>
              <TrendingBadge trending={c.virality >= 0.5 ? 1 : 0} virality={c.virality} />
            </p>
          </div>
          <div className="w-48"><ViralityMeter value={c.virality} /></div>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <MetricCard label="Priority" value={Math.round(c.priority ?? 0)} accent="text-orange-300" />
        <MetricCard label="Aggregate reach" value={fmtNum(c.total_engagement)} sub="weighted interactions" />
        <MetricCard label="Velocity" value={fmtNum(c.velocity)} sub="interactions / hr" />
        <MetricCard label="Reposts" value={c.size} sub="handles involved" />
      </div>

      <div>
        <h2 className="mb-2 text-sm font-bold text-slate-100">Posts in this trend</h2>
        {members.length === 0 ? (
          <EmptyState title="No posts" />
        ) : (
          <div className="card divide-y divide-ink-800 overflow-hidden">
            {members.map((m) => (
              <button key={m.case_id} onClick={() => nav(`/case/${m.case_id}`)}
                className="flex w-full items-center gap-4 px-4 py-3 text-left transition hover:bg-ink-850/50">
                <div className="w-[88px] shrink-0"><PriorityBar value={m.priority} /></div>
                <SeverityDot severity={m.severity} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="truncate text-sm font-medium text-slate-200">{m.author || m.mention_id}</span>
                    <PlatformChip source={m.source} />
                  </div>
                  <p className="mt-0.5 truncate text-xs text-slate-500">{m.summary || m.text}</p>
                </div>
                <span className="hidden text-[11px] tabular-nums text-slate-500 lg:block">{fmtNum(m.engagement_total)} reach</span>
                <StatusBadge status={m.status} />
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
