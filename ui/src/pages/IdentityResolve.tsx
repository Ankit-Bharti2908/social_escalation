import { KeyRound, Send, UserSearch } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useCase, usePostOutreach, useQueue, useResolveIdentity, useReview } from "../api/client";
import TraceTimeline from "../components/TraceTimeline";
import { EmptyState, SeverityDot, SourceChip, Spinner, StatusBadge } from "../components/ui";

const KINDS = [
  { value: "auto", label: "Auto-detect" },
  { value: "lead", label: "Lead id" },
  { value: "policy", label: "Policy / application" },
  { value: "claim", label: "Claim id" },
  { value: "phone", label: "Phone" },
  { value: "email", label: "Email" },
];

const input =
  "w-full rounded-lg border border-ink-700 bg-ink-850 px-3 py-2 text-sm text-slate-200 outline-none placeholder:text-slate-600 focus:border-indigo-500/60";

export default function IdentityResolve() {
  const { id } = useParams();
  const nav = useNavigate();
  const { data: queue } = useQueue({ status: "awaiting_identifier" });
  const pending = queue?.cases ?? [];
  const selected = id ?? pending[0]?.case_id;

  const { data: review } = useReview(selected);
  const { data: detail, isLoading } = useCase(selected);
  const outreach = usePostOutreach(selected ?? "");
  const resolve = useResolveIdentity(selected ?? "");

  const packet = review?.packet ?? null;
  const [message, setMessage] = useState("");
  const [ident, setIdent] = useState("");
  const [kind, setKind] = useState("auto");
  const [posted, setPosted] = useState(false);

  useEffect(() => {
    setMessage(packet?.outreach_draft ?? "");
    setIdent("");
    setKind("auto");
    setPosted(false);
  }, [selected, packet?.outreach_draft]);

  function doPost() {
    if (!message.trim()) return;
    outreach.mutate({ message }, { onSuccess: () => setPosted(true) });
  }
  function doResolve() {
    if (!ident.trim()) return;
    resolve.mutate(
      { identifier: ident, kind },
      { onSuccess: () => nav(`/case/${selected}`) }
    );
  }

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-[300px_1fr]">
      <div className="space-y-2">
        <h1 className="px-1 text-sm font-bold text-slate-100">
          Awaiting identifier <span className="text-slate-500">({pending.length})</span>
        </h1>
        {pending.length === 0 && (
          <EmptyState title="Nothing to resolve" hint="No cases are blocked on identity." />
        )}
        {pending.map((c) => (
          <button
            key={c.case_id}
            onClick={() => nav(`/resolve/${c.case_id}`)}
            className={`card w-full p-3 text-left transition ${
              selected === c.case_id ? "ring-1 ring-indigo-500/40" : "hover:border-ink-600"
            }`}
          >
            <div className="flex items-center gap-2">
              <SeverityDot severity={c.severity} />
              <SourceChip source={c.source} />
            </div>
            <p className="mt-1.5 line-clamp-2 text-xs text-slate-400">{c.text}</p>
          </button>
        ))}
      </div>

      <div className="space-y-4">
        {!selected ? (
          <EmptyState title="Select a case to resolve" />
        ) : isLoading || !detail ? (
          <div className="card p-8">
            <Spinner label="Loading case…" />
          </div>
        ) : (
          <>
            <div className="card p-5">
              <div className="flex items-center gap-2">
                <SeverityDot severity={detail.case.severity} />
                <SourceChip source={detail.case.source} />
                <StatusBadge status={detail.case.status} />
                {packet?.requested && (
                  <span className="chip border-cyan-500/30 bg-cyan-500/10 text-cyan-300">
                    needs: {String(packet.requested).replace(/_/g, " ")}
                  </span>
                )}
                {packet?.candidates && packet.candidates.length > 0 && (
                  <span className="chip border-ink-700 bg-ink-850 text-slate-400">
                    {packet.candidates.length} candidate{packet.candidates.length > 1 ? "s" : ""}
                  </span>
                )}
              </div>
              <p className="mt-3 text-sm text-slate-200">{detail.case.text}</p>
            </div>

            {!review?.paused && (
              <div className="card border-emerald-500/20 p-4 text-sm text-emerald-300">
                This case is no longer awaiting an identifier — it has moved on in the pipeline.
              </div>
            )}

            <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
              {/* Suggested outreach */}
              <div className="card p-4">
                <div className="mb-2 flex items-center gap-2">
                  <Send className="h-4 w-4 text-indigo-300" />
                  <h3 className="text-xs font-bold uppercase tracking-wide text-slate-400">
                    Suggested outreach
                  </h3>
                  {packet?.channel && (
                    <span className="chip border-ink-700 bg-ink-850 text-slate-400">
                      {packet.channel}
                    </span>
                  )}
                </div>
                <textarea
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                  rows={5}
                  placeholder="Message to the customer…"
                  className={input}
                />
                <div className="mt-2 flex items-center justify-between">
                  <p className="text-[11px] text-slate-600">
                    {posted ? "Posted — awaiting the customer's reply." : "Edit, then post on-channel."}
                  </p>
                  <button
                    onClick={doPost}
                    disabled={outreach.isPending || !message.trim() || !review?.paused}
                    className="btn-primary"
                  >
                    <Send className="h-4 w-4" /> {posted ? "Re-post" : `Post to ${packet?.channel || "channel"}`}
                  </button>
                </div>
                {posted && (
                  <span className="mt-2 inline-block chip border-emerald-500/30 bg-emerald-500/10 text-emerald-300">
                    outreach posted
                  </span>
                )}
              </div>

              {/* Manual resolver */}
              <div className="card p-4">
                <div className="mb-2 flex items-center gap-2">
                  <UserSearch className="h-4 w-4 text-indigo-300" />
                  <h3 className="text-xs font-bold uppercase tracking-wide text-slate-400">
                    Manual resolver
                  </h3>
                </div>
                <p className="mb-2 text-[11px] text-slate-500">
                  Enter a lead / policy / claim / phone / email you've confirmed. We'll verify the
                  customer and run RCA.
                </p>
                <input
                  value={ident}
                  onChange={(e) => setIdent(e.target.value)}
                  placeholder="e.g. POL-1029384 or 9876543210"
                  className={input}
                />
                <select value={kind} onChange={(e) => setKind(e.target.value)} className={`${input} mt-2`}>
                  {KINDS.map((k) => (
                    <option key={k.value} value={k.value}>
                      {k.label}
                    </option>
                  ))}
                </select>
                <button
                  onClick={doResolve}
                  disabled={resolve.isPending || !ident.trim() || !review?.paused}
                  className="btn-primary mt-3 w-full justify-center"
                >
                  <KeyRound className="h-4 w-4" /> Resolve &amp; run RCA
                </button>
              </div>
            </div>

            <div className="card p-5">
              <h3 className="mb-3 text-sm font-bold text-slate-100">Agent trace</h3>
              <TraceTimeline events={detail.events} />
            </div>
          </>
        )}
      </div>
    </div>
  );
}
