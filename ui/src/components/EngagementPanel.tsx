import { Plus, TrendingUp } from "lucide-react";
import { useState } from "react";
import { Area, AreaChart, CartesianGrid, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useAddEngagement, useEngagement } from "../api/client";
import { fmtNum } from "./ui";

const TIP = { contentStyle: { background: "#141926", border: "1px solid #252d42", borderRadius: 12, color: "#e2e8f0", fontSize: 12 } };

export default function EngagementPanel({ caseId }: { caseId: string }) {
  const { data } = useEngagement(caseId);
  const add = useAddEngagement(caseId);
  const [f, setF] = useState({ likes: "", comments: "", shares: "", views: "" });
  const set = (k: string, v: string) => setF((s) => ({ ...s, [k]: v }));
  const num = (v: string) => (v === "" ? 0 : Math.max(0, parseInt(v, 10) || 0));

  const snaps = data?.snapshots ?? [];
  const series = snaps.map((s) => ({
    t: new Date(s.captured_at).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }),
    total: s.total, likes: s.likes, comments: s.comments, shares: s.shares,
  }));
  const m = data?.metrics ?? {};
  const input = "w-full rounded-lg border border-ink-700 bg-ink-850 px-2 py-1.5 text-sm text-slate-200 outline-none placeholder:text-slate-600 focus:border-indigo-500/60";

  function submit() {
    add.mutate({ likes: num(f.likes), comments: num(f.comments), shares: num(f.shares), views: num(f.views) },
      { onSuccess: () => setF({ likes: "", comments: "", shares: "", views: "" }) });
  }

  return (
    <div className="card p-5">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-bold text-slate-100">Engagement &amp; attention</h3>
        <span className="inline-flex items-center gap-1 text-xs text-slate-500"><TrendingUp className="h-3.5 w-3.5" /> {snaps.length} snapshot{snaps.length === 1 ? "" : "s"}</span>
      </div>

      <div className="mb-4 grid grid-cols-4 gap-2 text-center">
        {[["Likes", m.likes], ["Comments", m.comments], ["Reshares", m.shares], ["Views", m.views]].map(([l, v]) => (
          <div key={l as string} className="rounded-lg border border-ink-800 bg-ink-900/40 py-2">
            <div className="text-sm font-bold tabular-nums text-slate-100">{fmtNum(v as number)}</div>
            <div className="text-[10px] uppercase tracking-wide text-slate-500">{l}</div>
          </div>
        ))}
      </div>

      {series.length >= 1 && (
        <ResponsiveContainer width="100%" height={170}>
          <AreaChart data={series} margin={{ top: 4, right: 6, left: -18, bottom: 0 }}>
            <defs>
              <linearGradient id="grad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#6366f1" stopOpacity={0.4} />
                <stop offset="100%" stopColor="#6366f1" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" stroke="#252d42" vertical={false} />
            <XAxis dataKey="t" tick={{ fill: "#64748b", fontSize: 10 }} minTickGap={24} />
            <YAxis tick={{ fill: "#64748b", fontSize: 10 }} tickFormatter={(v) => fmtNum(v)} width={42} />
            <Tooltip {...TIP} />
            <Area type="monotone" dataKey="total" name="reach" stroke="#818cf8" strokeWidth={2} fill="url(#grad)" />
            <Line type="monotone" dataKey="shares" name="reshares" stroke="#fb7185" strokeWidth={1.5} dot={false} />
          </AreaChart>
        </ResponsiveContainer>
      )}

      <div className="mt-4 border-t border-ink-800 pt-3">
        <div className="mb-2 text-[11px] uppercase tracking-wide text-slate-500">Add a snapshot</div>
        <div className="flex items-end gap-2">
          {[["likes", "Likes"], ["comments", "Comments"], ["shares", "Reshares"], ["views", "Views"]].map(([k, l]) => (
            <div key={k} className="flex-1">
              <input value={(f as any)[k]} onChange={(e) => set(k, e.target.value)} inputMode="numeric" placeholder={l} className={input} />
            </div>
          ))}
          <button onClick={submit} disabled={add.isPending} className="btn-primary shrink-0 px-3 py-1.5"><Plus className="h-4 w-4" /></button>
        </div>
        <p className="mt-1.5 text-[11px] text-slate-600">Latest observed totals — virality &amp; priority update automatically.</p>
      </div>
    </div>
  );
}
