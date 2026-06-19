import { Quote } from "lucide-react";
import type { CaseDetail } from "../types";
import { ConfidenceBar, pct } from "./ui";

function Field({ label, value, accent = "slate" }: { label: string; value: string; accent?: string }) {
  const cls = accent === "amber" ? "text-amber-300" : accent === "rose" ? "text-rose-300" : "text-slate-200";
  return (
    <div className="rounded-lg border border-ink-800 bg-ink-900/40 p-3">
      <div className="text-[11px] uppercase tracking-wide text-slate-500">{label}</div>
      <div className={`mt-0.5 text-sm font-semibold ${cls}`}>{value}</div>
    </div>
  );
}

export default function VerdictCard({ d }: { d: CaseDetail }) {
  const v = d.verdict;
  if (!v || !v.root_cause) {
    return (
      <div className="card p-5">
        <h3 className="text-sm font-bold text-slate-100">Adjudication</h3>
        <p className="mt-2 text-sm text-slate-500">No grounded verdict yet — case is inconclusive or still processing.</p>
      </div>
    );
  }
  const faultAccent = v.fault === "PB-ops" ? "amber" : v.fault === "insurer" ? "rose" : "slate";
  return (
    <div className="card space-y-4 p-5">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-bold text-slate-100">Adjudication</h3>
        <span className="chip border-ink-700 bg-ink-850 text-slate-300">{v.status}</span>
      </div>

      <div>
        <div className="text-[11px] uppercase tracking-wide text-slate-500">Root cause</div>
        <p className="mt-1 text-sm text-slate-200">{v.root_cause}</p>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <Field label="Fault" value={v.fault || "—"} accent={faultAccent} />
        <Field label="Proposed owner" value={v.proposed_owner || "—"} />
      </div>

      {v.causal_chain?.length > 0 && (
        <div className="space-y-2">
          <div className="text-[11px] uppercase tracking-wide text-slate-500">Cited causal chain</div>
          {v.causal_chain.map((c, i) => (
            <div key={i} className="rounded-lg border border-ink-800 bg-ink-900/40 p-3">
              <p className="flex gap-2 text-sm text-slate-200">
                <Quote className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500" />
                {c.statement}
              </p>
              <div className="mt-2 flex flex-wrap gap-1">
                {c.cites.map((id) => (
                  <span key={id} className="chip border-indigo-500/20 bg-indigo-500/10 font-mono text-[10px] text-indigo-300">
                    {id}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      <div>
        <div className="mb-2 flex items-center justify-between">
          <div className="text-[11px] uppercase tracking-wide text-slate-500">Composite confidence</div>
          <div className="text-sm font-bold text-slate-100">{pct(d.confidence?.composite ?? v.confidence)}</div>
        </div>
        <ConfidenceBar c={d.confidence} />
      </div>
    </div>
  );
}
