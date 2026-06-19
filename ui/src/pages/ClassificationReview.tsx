import { Check, X } from "lucide-react";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useClassificationReview } from "../api/client";
import type { ReviewRow } from "../types";
import { EmptyState, MetricCard, PlatformChip, Spinner, StatusBadge } from "../components/ui";

const FILTERS: { key: string; label: string; fn: (r: ReviewRow) => boolean }[] = [
  { key: "all", label: "All", fn: () => true },
  { key: "disagree", label: "Disagreements", fn: (r) => !r.agree },
  { key: "ours_workable", label: "We flagged", fn: (r) => r.ours_workable },
  { key: "ours_dismissed", label: "We dismissed", fn: (r) => !r.ours_workable },
  { key: "fn", label: "Missed (we dismissed, human kept)", fn: (r) => r.human_workable && !r.ours_workable },
  { key: "fp", label: "Over-flagged (we kept, human dropped)", fn: (r) => !r.human_workable && r.ours_workable },
];

function WkBadge({ on }: { on: boolean }) {
  return on ? (
    <span className="chip border-emerald-500/30 bg-emerald-500/10 text-emerald-300">workable</span>
  ) : (
    <span className="chip border-ink-700 bg-ink-850 text-slate-500">non-workable</span>
  );
}

const SENT_CLS: Record<string, string> = {
  negative: "text-rose-300", positive: "text-emerald-300", neutral: "text-slate-400",
  Negative: "text-rose-300", Positive: "text-emerald-300", Neutral: "text-slate-400",
};

export default function ClassificationReview() {
  const { data, isLoading } = useClassificationReview();
  const [filter, setFilter] = useState("disagree");
  const nav = useNavigate();

  const f = FILTERS.find((x) => x.key === filter)!;
  const rows = useMemo(() => (data?.rows ?? []).filter(f.fn), [data, f]);
  const s = data?.stats;
  const cm = s?.confusion;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-slate-100">Classification review</h1>
        <p className="text-sm text-slate-500">
          100 sampled tickets (50 workable / 50 non-workable per the human ORM export) pushed through our triage.
          Compare the agent's call against the human label.
        </p>
      </div>

      {isLoading ? (
        <div className="card p-8"><Spinner label="Loading review set…" /></div>
      ) : !data || data.count === 0 ? (
        <EmptyState title="No review set" hint="Run scripts/validate_classification.py then scripts/build_review_dataset.py." />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <MetricCard label="Agreement" value={`${s?.agree_pct ?? 0}%`} sub={`${s?.agree}/${s?.total} rows`} />
            <MetricCard label="We flagged workable" value={s?.ours_workable ?? 0} accent="text-emerald-300" sub={`human: ${s?.human_workable}`} />
            <MetricCard label="Missed (false neg.)" value={cm?.fn ?? 0} accent="text-amber-300" sub="human kept, we dropped" />
            <MetricCard label="Over-flagged (false pos.)" value={cm?.fp ?? 0} accent="text-rose-300" sub="we kept, human dropped" />
          </div>

          {/* confusion matrix */}
          <div className="card p-4">
            <div className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-500">Ours vs human (workable / not)</div>
            <div className="grid max-w-md grid-cols-[auto_1fr_1fr] gap-px overflow-hidden rounded-lg bg-ink-800 text-center text-sm">
              <div className="bg-ink-900 p-2" />
              <div className="bg-ink-900 p-2 text-[11px] font-medium text-slate-400">ours: workable</div>
              <div className="bg-ink-900 p-2 text-[11px] font-medium text-slate-400">ours: dismissed</div>
              <div className="bg-ink-900 p-2 text-[11px] font-medium text-slate-400">human: workable</div>
              <div className="bg-emerald-500/10 p-3 font-semibold tabular-nums text-emerald-300">{cm?.tp}</div>
              <div className="bg-amber-500/10 p-3 font-semibold tabular-nums text-amber-300">{cm?.fn}</div>
              <div className="bg-ink-900 p-2 text-[11px] font-medium text-slate-400">human: non-workable</div>
              <div className="bg-rose-500/10 p-3 font-semibold tabular-nums text-rose-300">{cm?.fp}</div>
              <div className="bg-emerald-500/10 p-3 font-semibold tabular-nums text-emerald-300">{cm?.tn}</div>
            </div>
          </div>

          <div className="flex flex-wrap gap-1 rounded-xl border border-ink-800 bg-ink-900/40 p-1">
            {FILTERS.map((x) => (
              <button key={x.key} onClick={() => setFilter(x.key)}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                  filter === x.key ? "bg-indigo-500/20 text-indigo-200" : "text-slate-400 hover:text-slate-200"}`}>
                {x.label}
              </button>
            ))}
          </div>

          {rows.length === 0 ? (
            <EmptyState title="None in this view" />
          ) : (
            <div className="card divide-y divide-ink-800 overflow-hidden">
              {rows.map((r) => (
                <button key={r.case_id} onClick={() => nav(`/case/${r.case_id}`)}
                  className="flex w-full items-start gap-3 px-4 py-3 text-left transition hover:bg-ink-850/50">
                  <div className="mt-0.5 shrink-0" title={r.agree ? "agree" : "disagree"}>
                    {r.agree
                      ? <Check className="h-4 w-4 text-emerald-400" />
                      : <X className="h-4 w-4 text-amber-400" />}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <PlatformChip source={r.platform} />
                      <span className={`text-[11px] font-medium ${SENT_CLS[r.human_sentiment] ?? "text-slate-400"}`}>
                        {r.human_sentiment}
                      </span>
                      {r.issue_type && r.ours_workable && (
                        <span className="chip border-ink-700 bg-ink-850 text-slate-400">{r.issue_type.replace(/_/g, " ")}</span>
                      )}
                    </div>
                    <p className="mt-1 truncate text-sm text-slate-200">{r.content || "(no text)"}</p>
                    <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                      <span className="text-slate-500">human:</span> <WkBadge on={r.human_workable} />
                      <span className="text-slate-600">·</span>
                      <span className="text-slate-500">ours:</span> <WkBadge on={r.ours_workable} />
                      {r.ours_workable && r.severity ? <span className="text-slate-600">· sev {r.severity}</span> : null}
                      {r.dismissal_reason ? <span className="text-slate-600">· {r.dismissal_reason}</span> : null}
                    </div>
                  </div>
                  <div className="hidden shrink-0 items-center gap-2 sm:flex">
                    <StatusBadge status={r.ours_status} />
                  </div>
                </button>
              ))}
            </div>
          )}

          <p className="text-xs text-slate-600">
            Note: the human "Workable" bucket includes appreciation, brand/PR and news posts the desk engages with —
            not only complaints — so disagreements are largely definitional. Use the
            <span className="text-amber-400"> Missed</span> view to find genuine complaint-recall gaps.
          </p>
        </>
      )}
    </div>
  );
}
