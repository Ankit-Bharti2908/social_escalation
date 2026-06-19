import { Check, Pencil, X } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useCase, useQueue, useReviewDecision } from "../api/client";
import TraceTimeline from "../components/TraceTimeline";
import VerdictCard from "../components/VerdictCard";
import { EmptyState, SeverityDot, SourceChip, Spinner, StatusBadge } from "../components/ui";

export default function Review() {
  const { id } = useParams();
  const nav = useNavigate();
  const { data: queue } = useQueue({ status: "awaiting_review" });
  const pending = queue?.cases ?? [];
  const selected = id ?? pending[0]?.case_id;
  const { data, isLoading } = useCase(selected);
  const decide = useReviewDecision(selected ?? "");

  const [editing, setEditing] = useState(false);
  const [owner, setOwner] = useState("");
  const [reply, setReply] = useState("");

  useEffect(() => {
    if (data?.verdict) {
      setOwner(data.verdict.proposed_owner || "");
      setReply(data.draft || data.verdict.draft_reply || "");
      setEditing(false);
    }
  }, [selected, data?.verdict?.proposed_owner]);

  function act(action: string) {
    const edits = action === "edit" ? { proposed_owner: owner, draft_reply: reply } : undefined;
    decide.mutate({ action, edits }, { onSuccess: () => nav("/review") });
  }

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-[300px_1fr]">
      <div className="space-y-2">
        <h1 className="px-1 text-sm font-bold text-slate-100">
          Awaiting review <span className="text-slate-500">({pending.length})</span>
        </h1>
        {pending.length === 0 && <EmptyState title="Inbox zero" hint="No cases need human approval." />}
        {pending.map((c) => (
          <button
            key={c.case_id}
            onClick={() => nav(`/review/${c.case_id}`)}
            className={`card w-full p-3 text-left transition ${selected === c.case_id ? "ring-1 ring-indigo-500/40" : "hover:border-ink-600"}`}
          >
            <div className="flex items-center gap-2">
              <SeverityDot severity={c.severity} />
              <SourceChip source={c.source} />
              {c.is_grievance ? <span className="chip border-fuchsia-500/30 bg-fuchsia-500/10 text-fuchsia-300">grievance</span> : null}
            </div>
            <p className="mt-1.5 line-clamp-2 text-xs text-slate-400">{c.text}</p>
          </button>
        ))}
      </div>

      <div className="space-y-4">
        {!selected ? (
          <EmptyState title="Select a case to review" />
        ) : isLoading || !data ? (
          <div className="card p-8"><Spinner label="Loading packet…" /></div>
        ) : (
          <>
            <div className="card p-5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <SeverityDot severity={data.case.severity} />
                  <SourceChip source={data.case.source} />
                  <StatusBadge status={data.case.status} />
                </div>
                {data.paused ? (
                  <span className="chip border-amber-500/30 bg-amber-500/10 text-amber-300">awaiting your decision</span>
                ) : (
                  <span className="chip border-emerald-500/30 bg-emerald-500/10 text-emerald-300">resolved</span>
                )}
              </div>
              <p className="mt-3 text-sm text-slate-200">{data.case.text}</p>
            </div>

            <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
              <VerdictCard d={data} />
              <div className="space-y-4">
                {data.tripwire?.reasons && data.tripwire.reasons.length > 0 && (
                  <div className="card border-rose-500/20 p-4">
                    <h3 className="text-xs font-bold uppercase tracking-wide text-rose-300">Why escalated</h3>
                    <div className="mt-2 flex flex-wrap gap-1">
                      {data.tripwire.reasons.map((r) => (
                        <span key={r} className="chip border-rose-500/30 bg-rose-500/10 text-rose-300">{r}</span>
                      ))}
                    </div>
                  </div>
                )}
                <div className="card p-4">
                  <div className="mb-2 flex items-center justify-between">
                    <h3 className="text-xs font-bold uppercase tracking-wide text-slate-400">Suggested reply</h3>
                    <button onClick={() => setEditing((e) => !e)} className="text-xs text-indigo-300 hover:text-indigo-200">
                      <Pencil className="mr-1 inline h-3 w-3" />{editing ? "cancel" : "edit"}
                    </button>
                  </div>
                  {editing ? (
                    <div className="space-y-2">
                      <input value={owner} onChange={(e) => setOwner(e.target.value)} placeholder="Proposed owner"
                        className="w-full rounded-lg border border-ink-700 bg-ink-850 px-3 py-2 text-sm text-slate-200 outline-none focus:border-indigo-500/50" />
                      <textarea value={reply} onChange={(e) => setReply(e.target.value)} rows={4}
                        className="w-full rounded-lg border border-ink-700 bg-ink-850 px-3 py-2 text-sm text-slate-200 outline-none focus:border-indigo-500/50" />
                    </div>
                  ) : (
                    <p className="text-sm text-slate-200">{reply || "—"}</p>
                  )}
                </div>
              </div>
            </div>

            {data.paused && (
              <div className="card flex items-center justify-end gap-2 p-4">
                <button onClick={() => act("reject")} disabled={decide.isPending} className="btn-ghost text-rose-300">
                  <X className="h-4 w-4" /> Reject
                </button>
                {editing && (
                  <button onClick={() => act("edit")} disabled={decide.isPending} className="btn-ghost text-amber-300">
                    <Pencil className="h-4 w-4" /> Save &amp; approve
                  </button>
                )}
                <button onClick={() => act("approve")} disabled={decide.isPending} className="btn-primary">
                  <Check className="h-4 w-4" /> Approve &amp; post
                </button>
              </div>
            )}

            <div className="card p-5">
              <h3 className="mb-3 text-sm font-bold text-slate-100">Agent trace</h3>
              <TraceTimeline events={data.events} />
            </div>
          </>
        )}
      </div>
    </div>
  );
}
