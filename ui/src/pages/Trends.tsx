import { Flame, Repeat2, Users } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useTrends } from "../api/client";
import { EmptyState, PriorityPill, Spinner, TrendingBadge, ViralityMeter, fmtNum } from "../components/ui";

export default function Trends() {
  const { data, isLoading } = useTrends();
  const nav = useNavigate();
  const trends = data?.trends ?? [];

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-slate-100">Trends</h1>
        <p className="text-sm text-slate-500">Reposts of the same issue merged into one cluster — ranked by aggregate attention.</p>
      </div>

      {isLoading ? (
        <div className="card p-8"><Spinner label="Loading trends…" /></div>
      ) : trends.length === 0 ? (
        <EmptyState title="No trends yet" hint="Trends form automatically when the same issue is reposted by multiple handles." />
      ) : (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
          {trends.map((t) => (
            <button key={t.cluster_id} onClick={() => nav(`/trends/${t.cluster_id}`)}
              className="card p-5 text-left transition hover:border-ink-600">
              <div className="flex items-start justify-between gap-2">
                <h3 className="text-sm font-bold capitalize text-slate-100">{t.label || "—"}</h3>
                <PriorityPill value={t.priority} />
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-slate-400">
                <span className="chip border-ink-700 bg-ink-850 text-slate-300">
                  <Repeat2 className="h-3 w-3" /> {t.size} {t.size === 1 ? "post" : "reposts"}
                </span>
                {t.size > 1 && <span className="chip border-violet-500/30 bg-violet-500/10 text-violet-300"><Users className="h-3 w-3" /> multi-handle</span>}
                <TrendingBadge trending={t.virality >= 0.5 ? 1 : 0} virality={t.virality} />
              </div>
              <div className="mt-4 space-y-2">
                <ViralityMeter value={t.virality} />
                <div className="flex items-center justify-between text-xs text-slate-500">
                  <span className="inline-flex items-center gap-1"><Flame className="h-3 w-3" /> reach</span>
                  <span className="tabular-nums text-slate-300">{fmtNum(t.total_engagement)}</span>
                </div>
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
