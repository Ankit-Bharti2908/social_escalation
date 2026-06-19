import { ArrowLeft, ExternalLink, Flame, Image as ImageIcon, Repeat2, ShieldCheck, Users, Video } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useCase } from "../api/client";
import EngagementPanel from "../components/EngagementPanel";
import TraceTimeline from "../components/TraceTimeline";
import VerdictCard from "../components/VerdictCard";
import {
  Chip, PlatformChip, PriorityPill, SeverityDot, Spinner, StatusBadge,
  TrendingBadge, fmtDateTime, fmtNum,
} from "../components/ui";

export default function CaseDetail() {
  const { id } = useParams();
  const { data, isLoading } = useCase(id);
  const nav = useNavigate();

  if (isLoading || !data) return <div className="card p-8"><Spinner label="Loading case…" /></div>;
  const c = data.case;
  const post = data.post;
  const multi = (data.cluster_size ?? 0) > 1;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <button onClick={() => nav(-1)} className="btn-ghost"><ArrowLeft className="h-4 w-4" /> Back</button>
        <div className="flex items-center gap-2">
          <PriorityPill value={c.priority} />
          <TrendingBadge trending={c.trending} virality={c.virality} />
          <StatusBadge status={c.status} />
          {data.paused && <Link to={`/review/${id}`} className="btn-primary"><ShieldCheck className="h-4 w-4" /> Review</Link>}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1fr_420px]">
        <div className="space-y-4">
          {/* Social post card */}
          <div className="card p-5">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-full bg-ink-800 text-sm font-bold text-slate-300">
                  {(c.author || "?").replace(/^@/, "").slice(0, 2).toUpperCase()}
                </div>
                <div className="leading-tight">
                  <div className="text-sm font-semibold text-slate-100">{post?.author_name || c.author || "Unknown"}</div>
                  <div className="text-xs text-slate-500">
                    {post?.author_handle || ""}
                    {post?.author_followers ? <> · {fmtNum(post.author_followers)} followers</> : null}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <PlatformChip source={c.source} />
                {c.post_url && (
                  <a href={c.post_url} target="_blank" rel="noreferrer" className="rounded-lg p-1.5 text-slate-500 hover:bg-ink-800 hover:text-indigo-300" title="Open original post">
                    <ExternalLink className="h-4 w-4" />
                  </a>
                )}
              </div>
            </div>

            <p className="mt-3 text-sm leading-relaxed text-slate-200">{post?.content || c.text}</p>

            {post?.attachments && post.attachments.length > 0 && (
              <div className="mt-3 flex flex-wrap gap-2">
                {post.attachments.map((a, i) => (
                  <a key={i} href={a.url} target="_blank" rel="noreferrer"
                    className="inline-flex items-center gap-1.5 rounded-lg border border-ink-700 bg-ink-850 px-2.5 py-1.5 text-xs text-slate-300 hover:border-ink-600">
                    {a.kind === "video" ? <Video className="h-3.5 w-3.5" /> : <ImageIcon className="h-3.5 w-3.5" />}
                    {a.kind}
                  </a>
                ))}
              </div>
            )}

            <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
              <SeverityDot severity={c.severity} />
              {c.product && <Chip>{c.product}</Chip>}
              {c.issue_type && <Chip>{c.issue_type.replace(/_/g, " ")}</Chip>}
              {c.identity_tier ? <Chip>identity · tier {c.identity_tier}</Chip> : null}
              {c.posted_at && <span className="text-slate-600">· posted {fmtDateTime(c.posted_at)}</span>}
            </div>

            {multi && data.cluster && (
              <Link to={`/trends/${data.cluster.cluster_id}`}
                className="mt-3 flex items-center justify-between rounded-lg border border-violet-500/25 bg-violet-500/5 px-3 py-2 text-xs text-violet-200 hover:bg-violet-500/10">
                <span className="inline-flex items-center gap-1.5"><Users className="h-3.5 w-3.5" /> Part of a trend · {data.cluster_size} reposts of “{data.cluster.label}”</span>
                <span className="inline-flex items-center gap-1"><Flame className="h-3 w-3" /> view trend</span>
              </Link>
            )}

            {post?.top_comments && post.top_comments.length > 0 && (
              <div className="mt-3 space-y-1.5 border-t border-ink-800 pt-3">
                <div className="text-[11px] uppercase tracking-wide text-slate-500">Top comments</div>
                {post.top_comments.slice(0, 4).map((cm, i) => (
                  <div key={i} className="flex items-start gap-2 text-xs text-slate-400">
                    <span className="font-medium text-slate-300">{cm.author || "—"}</span>
                    <span className="min-w-0 flex-1">{cm.text}</span>
                    {cm.likes ? <span className="inline-flex items-center gap-0.5 text-slate-600"><Repeat2 className="h-3 w-3" />{fmtNum(cm.likes)}</span> : null}
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="card p-5">
            <h3 className="mb-3 text-sm font-bold text-slate-100">Agent trace</h3>
            <TraceTimeline events={data.events} />
          </div>
        </div>

        <div className="space-y-4">
          {id && <EngagementPanel caseId={id} />}
          <VerdictCard d={data} />

          {data.tripwire?.reasons && data.tripwire.reasons.length > 0 && (
            <div className="card border-rose-500/20 p-4">
              <h3 className="text-xs font-bold uppercase tracking-wide text-rose-300">Risk tripwire</h3>
              <div className="mt-2 flex flex-wrap gap-1">
                {data.tripwire.reasons.map((r) => (
                  <span key={r} className="chip border-rose-500/30 bg-rose-500/10 text-rose-300">{r}</span>
                ))}
              </div>
            </div>
          )}

          {data.feasibility?.rationale && (
            <div className="card p-4">
              <h3 className="text-xs font-bold uppercase tracking-wide text-slate-400">Feasibility check</h3>
              <p className="mt-1 text-xs text-slate-300">{data.feasibility.rationale}</p>
            </div>
          )}

          {data.draft && (
            <div className="card p-4">
              <h3 className="text-xs font-bold uppercase tracking-wide text-slate-400">Drafted reply</h3>
              <p className="mt-1 text-sm text-slate-200">{data.draft}</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
