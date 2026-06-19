import {
  AlertTriangle, Brain, CheckCircle2, Fingerprint, Filter, Gavel, Pause,
  Play, Search, Send, ShieldAlert,
} from "lucide-react";
import type { TraceEvent } from "../types";
import { fmtTime } from "./ui";

const NODE_ICON: Record<string, any> = {
  triage: Filter, dismiss: AlertTriangle, identity: Fingerprint, ask_identifier: Pause,
  rematch: Play, regulatory: ShieldAlert, grievance_open: ShieldAlert, orchestrator: Brain,
  investigator: Search, synthesizer: Brain, critic: CheckCircle2, judgment: Gavel,
  draft: Send, hitl: Pause, post: Send, close: AlertTriangle, grievance_close: ShieldAlert,
};

const PHASE_COLOR: Record<string, string> = {
  triage: "text-sky-300", identity: "text-cyan-300", regulatory: "text-fuchsia-300",
  rca: "text-violet-300", judgment: "text-amber-300", governance: "text-emerald-300",
};

export default function TraceTimeline({ events }: { events: TraceEvent[] }) {
  return (
    <ol className="relative space-y-1">
      {events.map((e, i) => {
        const Icon = NODE_ICON[e.node] ?? CheckCircle2;
        const color = PHASE_COLOR[e.phase] ?? "text-slate-300";
        const interrupt = e.kind === "interrupt";
        return (
          <li key={e.event_id} className="relative flex gap-3 pl-1">
            <div className="flex flex-col items-center">
              <div className={`flex h-7 w-7 items-center justify-center rounded-lg border border-ink-700 bg-ink-850 ${color}`}>
                <Icon className="h-3.5 w-3.5" />
              </div>
              {i < events.length - 1 && <div className="my-0.5 w-px flex-1 bg-ink-700" />}
            </div>
            <div className={`mb-1 flex-1 rounded-lg border px-3 py-2 ${interrupt ? "border-amber-500/30 bg-amber-500/5" : "border-ink-800 bg-ink-900/40"}`}>
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-semibold text-slate-200">
                  {e.node}
                  {e.iter ? <span className="ml-1 text-slate-500">· iter {e.iter}</span> : null}
                </span>
                <span className="text-[10px] tabular-nums text-slate-500">{fmtTime(e.ts)}</span>
              </div>
              <p className="mt-0.5 text-xs text-slate-400">{e.summary}</p>
              {e.evidence_ids?.length > 0 && (
                <div className="mt-1.5 flex flex-wrap gap-1">
                  {e.evidence_ids.map((id) => (
                    <span key={id} className="chip border-indigo-500/20 bg-indigo-500/10 font-mono text-[10px] text-indigo-300">
                      {id}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
