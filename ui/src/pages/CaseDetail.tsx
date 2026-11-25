import { Fragment, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { motion } from "framer-motion";
import {
  ArrowLeft, BellRing, BookOpen, Building2, Check, ChevronDown, ChevronRight, Circle, Clock, Copy,
  FileText, GitBranch, Heart, HelpCircle, Inbox, ListChecks, Loader2, Mail, MessageCircle,
  MessageSquareReply, Pencil, Phone, Repeat2, ScanText, Send, Sparkles, Tags, Ticket, TriangleAlert,
  UserCog, UserSearch, Users,
} from "lucide-react";
import { toast } from "sonner";
import { cn } from "@/lib/utils";
import { useCaseDetail, usePostReply, useResolveManual, useSaveReplyDraft } from "@/api/client";
import { SectionCard, EmptyState } from "@/components/common";
import { Button } from "@/components/ui/button";
import {
  Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Skeleton } from "@/components/ui/skeleton";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import {
  Chip, CategoryBadge, ChannelBadge, DataBadge, OutcomeBadge, PriorityBadge, SentimentBadge, type Tone,
} from "@/components/badges";
import { ConfidenceMeter } from "@/components/bars";
import { MiniSparkline, RadialGauge } from "@/components/viz";
import { fmtDate, fmtDateTime, fmtDuration, fmtNum } from "@/lib/format";
import { routePoc, BU_POCS, type BuPoc } from "@/lib/poc";
import { caseSla, engagementHistory } from "@/mock";
import type {
  CaseDetail as CaseDetailT, Entry, IdentityResolution, RcaAnalysis, RcaEvent, RcaEvidence, Reply,
  TraceEvent,
} from "@/types";

const inputCls =
  "h-9 w-full rounded-lg border border-border bg-background px-3 text-sm outline-none ring-ring placeholder:text-muted-foreground focus-visible:ring-2";
const errMsg = (e: unknown) => (e instanceof Error ? e.message : String(e));

const TONE_TEXT: Record<Tone, string> = {
  brand: "text-brand", info: "text-info", good: "text-good", warn: "text-warn", bad: "text-bad", muted: "text-muted-foreground",
};

const NODE_META: Record<string, { label: string; Icon: typeof Inbox; tone: Tone }> = {
  entry: { label: "Entry", Icon: Inbox, tone: "muted" },
  dedup: { label: "Dedup", Icon: Copy, tone: "muted" },
  classify: { label: "Classify", Icon: Tags, tone: "info" },
  respond: { label: "Reply", Icon: MessageSquareReply, tone: "good" },
  extract: { label: "Extract", Icon: ScanText, tone: "info" },
  resolve: { label: "Identity", Icon: UserSearch, tone: "brand" },
  rca: { label: "RCA", Icon: GitBranch, tone: "bad" },
  rca_reply: { label: "Draft reply", Icon: MessageSquareReply, tone: "good" },
  ask_details: { label: "Ask details", Icon: HelpCircle, tone: "warn" },
  human: { label: "Human", Icon: UserCog, tone: "warn" },
};

const fmtVal = (v: unknown): string =>
  v == null ? "—" : typeof v === "boolean" ? (v ? "yes" : "no") : typeof v === "object" ? JSON.stringify(v) : String(v);

const initials = (s: string) =>
  s.replace(/[^a-zA-Z ]/g, "").trim().split(/\s+/).slice(0, 2).map((w) => w[0]?.toUpperCase()).join("") || "·";

function KV({ data }: { data: Record<string, unknown> }) {
  const keys = Object.keys(data ?? {});
  if (!keys.length) return null;
  return (
    <div className="mt-2 grid grid-cols-1 gap-x-4 gap-y-1 rounded-lg border border-border/60 bg-muted/40 p-2.5 sm:grid-cols-2">
      {keys.map((k) => (
        <div key={k} className="flex justify-between gap-3 text-[11.5px]">
          <span className="text-muted-foreground">{k}</span>
          <span className="mono truncate text-right">{fmtVal(data[k])}</span>
        </div>
      ))}
    </div>
  );
}

function GraphFlow({ events }: { events: TraceEvent[] }) {
  if (!events.length) return <EmptyState>No pipeline run recorded.</EmptyState>;
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {events.map((e, i) => {
        const m = NODE_META[e.node] ?? { label: e.node, Icon: Circle, tone: "muted" as Tone };
        return (
          <Fragment key={i}>
            <Popover>
              <PopoverTrigger asChild>
                <button className="flex min-w-[112px] flex-col gap-1 rounded-lg border border-border bg-card p-2.5 text-left shadow-soft transition-colors hover:border-primary/40 hover:bg-muted">
                  <div className="flex items-center gap-1.5">
                    <m.Icon className={cn("h-4 w-4", TONE_TEXT[m.tone])} />
                    <span className="text-xs font-semibold">{m.label}</span>
                  </div>
                  <span className="truncate text-[10px] text-muted-foreground">{e.status}</span>
                </button>
              </PopoverTrigger>
              <PopoverContent align="start" className="w-72">
                <div className="flex items-center gap-2">
                  <m.Icon className={cn("h-4 w-4", TONE_TEXT[m.tone])} />
                  <span className="text-sm font-semibold">{m.label}</span>
                  <Chip tone={m.tone} className="ml-auto">{e.status}</Chip>
                </div>
                {e.summary && <p className="mt-1 text-xs text-muted-foreground">{e.summary}</p>}
                <KV data={e.data} />
              </PopoverContent>
            </Popover>
            {i < events.length - 1 && <ChevronRight className="h-4 w-4 shrink-0 text-muted-foreground/60" />}
          </Fragment>
        );
      })}
    </div>
  );
}

function SourceRefs({ refs }: { refs: string[] }) {
  const [showAll, setShowAll] = useState(false);
  if (!refs?.length) return null;
  const shown = showAll ? refs : refs.slice(0, 2);
  return (
    <div className="mt-1.5 flex flex-wrap items-center gap-1">
      {shown.map((s, i) => (
        <span key={i} className="mono rounded border border-border bg-muted px-1.5 py-0.5 text-[10px] text-muted-foreground">{s}</span>
      ))}
      {refs.length > 2 && (
        <button
          type="button"
          onClick={() => setShowAll((v) => !v)}
          className="rounded border border-border/70 px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
        >
          {showAll ? "show less" : `+${refs.length - 2} more`}
        </button>
      )}
    </div>
  );
}

const EVIDENCE_ICON: Record<string, typeof FileText> = {
  Email: Mail, Chat: MessageCircle, "Phone call": Phone, Ticket: Ticket,
  "Ticket log": Ticket, "Insurer note": Building2, SOP: BookOpen,
};

// Human-readable ground-truth citations (date / channel / ticket id / call id) for each claim.
// Falls back to raw refs for older RCAs that predate the evidence catalog.
function Evidence({ items, refs }: { items?: RcaEvidence[]; refs: string[] }) {
  const [showAll, setShowAll] = useState(false);
  if (!items?.length) return <SourceRefs refs={refs} />;
  const shown = showAll ? items : items.slice(0, 2);
  return (
    <div className="mt-2 flex flex-wrap items-center gap-1.5">
      {shown.map((e, i) => {
        const Icon = EVIDENCE_ICON[e.source] ?? FileText;
        return (
          <span
            key={i}
            title={e.detail || undefined}
            className="inline-flex items-center gap-1.5 rounded-md border border-border bg-muted/60 px-2 py-0.5 text-[11px] text-muted-foreground"
          >
            <Icon className="h-3 w-3 shrink-0 text-primary/70" />
            {e.cited_as}
          </span>
        );
      })}
      {items.length > 2 && (
        <button
          type="button"
          onClick={() => setShowAll((v) => !v)}
          className="rounded-md border border-border/70 px-2 py-0.5 text-[11px] font-medium text-primary transition-colors hover:bg-primary/10"
        >
          {showAll ? "show less" : `+${items.length - 2} more`}
        </button>
      )}
    </div>
  );
}

function groupEventsByDay(events: RcaEvent[]): { day: string; events: RcaEvent[] }[] {
  const order: string[] = [];
  const map: Record<string, RcaEvent[]> = {};
  for (const ev of events) {
    const day = ev.date || "Undated";
    if (!map[day]) {
      map[day] = [];
      order.push(day);
    }
    map[day].push(ev);
  }
  return order.map((day) => ({ day, events: map[day] }));
}

/** Event timeline: grouped into per-day sub-trees, collapsible, filterable by evidence source type. */
function RcaTimeline({ events }: { events: RcaEvent[] }) {
  const [collapsed, setCollapsed] = useState(true);
  const [typeFilter, setTypeFilter] = useState("all");

  const types = useMemo(
    () => Array.from(new Set(events.flatMap((e) => e.evidence?.map((v) => v.source) ?? []))),
    [events],
  );
  const filtered = useMemo(
    () =>
      typeFilter === "all"
        ? events
        : events.filter((e) => e.evidence?.some((v) => v.source === typeFilter)),
    [events, typeFilter],
  );
  const groups = useMemo(() => groupEventsByDay(filtered), [filtered]);

  return (
    <SectionCard
      title="Event timeline"
      description={`${events.length} event${events.length === 1 ? "" : "s"} grouped by day`}
      icon={<Clock className="h-4 w-4" />}
      tone="info"
      action={
        <div className="flex items-center gap-1.5">
          <Select value={typeFilter} onValueChange={setTypeFilter}>
            <SelectTrigger className="h-7 w-[136px] text-[11px]">
              <SelectValue placeholder="All sources" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all" className="text-xs">All sources</SelectItem>
              {types.map((t) => (
                <SelectItem key={t} value={t} className="text-xs">{t}</SelectItem>
              ))}
            </SelectContent>
          </Select>
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? "Show timeline" : "Hide timeline"}
            className="grid h-7 w-7 place-items-center rounded-md border border-border text-muted-foreground transition-colors hover:bg-muted"
          >
            <ChevronDown className={cn("h-4 w-4 transition-transform", collapsed && "-rotate-90")} />
          </button>
        </div>
      }
    >
      {collapsed ? (
        <button
          type="button"
          onClick={() => setCollapsed(false)}
          className="w-full rounded-lg border border-dashed border-border py-3 text-center text-xs text-muted-foreground transition-colors hover:bg-muted/50"
        >
          {filtered.length} event{filtered.length === 1 ? "" : "s"} hidden — show timeline
        </button>
      ) : groups.length === 0 ? (
        <EmptyState icon={<Clock className="h-5 w-5" />}>No events match this source.</EmptyState>
      ) : (
        <div className="space-y-5">
          {groups.map(({ day, events: dayEvents }) => (
            <div key={day}>
              <div className="mb-2 flex items-center gap-2">
                <span className="inline-flex items-center gap-1.5 rounded-full bg-info/10 px-2.5 py-0.5 text-[11px] font-semibold text-info">
                  <Clock className="h-3 w-3" />
                  {day === "Undated" ? "Undated" : fmtDate(day)}
                </span>
                <span className="text-[10.5px] text-muted-foreground">
                  {dayEvents.length} event{dayEvents.length === 1 ? "" : "s"}
                </span>
                <span className="h-px flex-1 bg-border/60" />
              </div>
              <ol className="relative ml-1 space-y-3 border-l border-border/70 pl-5">
                {dayEvents.map((ev, i) => (
                  <li key={i} className="relative">
                    <span className="absolute -left-[22px] top-1.5 h-2 w-2 rounded-full bg-info ring-4 ring-card" />
                    <div className="text-[13px] text-foreground">{ev.description}</div>
                    <Evidence items={ev.evidence} refs={ev.source_refs} />
                  </li>
                ))}
              </ol>
            </div>
          ))}
        </div>
      )}
    </SectionCard>
  );
}

function RcaPanel({ rca }: { rca: RcaAnalysis }) {
  const r = rca.result;
  const gapsByCat: Record<string, typeof r.identified_gaps> = {};
  for (const g of r.identified_gaps) (gapsByCat[g.category] ||= []).push(g);
  const aiCols = [
    { label: "Product", items: r.action_items.product },
    { label: "Process", items: r.action_items.process },
    { label: "BD team", items: r.action_items.bd_team },
    { label: "Communications", items: r.action_items.communications },
  ];
  return (
    <div className="space-y-5">
      <SectionCard
        title="Root cause analysis"
        description={`lead ${rca.lead_id} · ${rca.model}`}
        icon={<GitBranch className="h-4 w-4" />}
        tone="brand"
        action={<div className="flex items-center gap-2 text-xs text-muted-foreground">grounding <ConfidenceMeter value={r.confidence} /></div>}
      >
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
          <Field label="Issue type" value={r.issue_type} />
          <Field label="Sub-issue" value={r.sub_issue_type} />
          <Field label="Insurer" value={r.insurer} />
        </div>
        <Block title="Case summary">{r.case_summary}</Block>
        <Block title="Root cause" strong>{r.root_cause}</Block>
        <Block title="Current standing">{r.current_standing}</Block>
      </SectionCard>

      {Object.keys(gapsByCat).length > 0 && (
        <SectionCard
          title="Identified gaps"
          description="Grounded to fetched evidence"
          icon={<TriangleAlert className="h-4 w-4" />}
          tone="bad"
        >
          <div className="space-y-4">
            {Object.entries(gapsByCat).map(([cat, gaps]) => (
              <div key={cat}>
                <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">{cat}</div>
                <div className="space-y-2">
                  {gaps.map((g, i) => (
                    <div key={i} className="rounded-lg border border-border/60 bg-muted/30 p-3">
                      <div className="text-[13px] font-semibold">{g.title}</div>
                      <div className="text-xs text-muted-foreground">{g.detail}</div>
                      <Evidence items={g.evidence} refs={g.source_refs} />
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </SectionCard>
      )}

      {r.events.length > 0 && <RcaTimeline events={r.events} />}

      <SectionCard
        title="Action items"
        description="Owners & next steps"
        icon={<ListChecks className="h-4 w-4" />}
        tone="good"
      >
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {aiCols.map((col) => (
            <div key={col.label} className="rounded-lg border border-border/60 p-3">
              <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">{col.label}</div>
              {col.items.length ? (
                <ul className="list-disc space-y-1 pl-4 text-xs text-muted-foreground">
                  {col.items.map((it, i) => <li key={i}>{it}</li>)}
                </ul>
              ) : (
                <span className="text-xs text-muted-foreground/60">—</span>
              )}
            </div>
          ))}
        </div>
      </SectionCard>
    </div>
  );
}

function Field({ label, value, tone }: { label: string; value?: React.ReactNode; tone?: Tone }) {
  return (
    <div>
      <div className="text-[10.5px] uppercase tracking-wide text-muted-foreground">{label}</div>
      <div className={cn("text-[13px] font-semibold", tone && TONE_TEXT[tone])}>{value ?? "—"}</div>
    </div>
  );
}

function Block({ title, children, strong }: { title: string; children: React.ReactNode; strong?: boolean }) {
  return (
    <div className="mt-4 border-t border-border/60 pt-3">
      <div className="mb-1 text-[12px] font-semibold">{title}</div>
      <p className={cn("text-[13px] leading-relaxed", strong ? "text-foreground" : "text-muted-foreground")}>{children}</p>
    </div>
  );
}

function EngagementPanel({ meta, id }: { meta: Record<string, any>; id: string }) {
  const eng = (meta?.engagement ?? {}) as Record<string, number>;
  const followers = meta?.followers as number | undefined;
  const items: { label: string; value: number; Icon: typeof Heart }[] = [];
  if (followers != null) items.push({ label: "followers", value: followers, Icon: Users });
  if (eng.likes != null) items.push({ label: "likes", value: eng.likes, Icon: Heart });
  if (eng.comments != null) items.push({ label: "comments", value: eng.comments, Icon: MessageCircle });
  if (eng.replies != null) items.push({ label: "replies", value: eng.replies, Icon: MessageCircle });
  if (eng.shares != null) items.push({ label: "shares", value: eng.shares, Icon: Repeat2 });
  if (eng.reposts != null) items.push({ label: "reposts", value: eng.reposts, Icon: Repeat2 });
  if (!items.length) return null;
  return (
    <SectionCard title="Engagement" tone="brand" description="Public attention on this mention" icon={<Heart className="h-4 w-4" />} action={<DataBadge />}>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        {items.map((it) => (
          <div key={it.label} className="rounded-lg border border-border/60 bg-muted/30 px-3 py-2">
            <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground"><it.Icon className="h-3 w-3" /> {it.label}</div>
            <div className="num mt-0.5 text-lg font-semibold">{fmtNum(it.value)}</div>
          </div>
        ))}
      </div>
      <div className="mt-3">
        <div className="mb-1 text-[11px] text-muted-foreground">Attention over time</div>
        <MiniSparkline data={engagementHistory(id)} tone="brand" height={48} />
      </div>
    </SectionCard>
  );
}

function HeaderSkeleton() {
  return (
    <div className="space-y-5">
      <Skeleton className="h-7 w-40" />
      <Skeleton className="h-40 w-full rounded-xl" />
      <Skeleton className="h-64 w-full rounded-xl" />
    </div>
  );
}

function ManualField({
  label, value, onChange, placeholder,
}: { label: string; value: string; onChange: (v: string) => void; placeholder?: string }) {
  return (
    <label className="block space-y-1.5">
      <span className="text-xs font-medium text-muted-foreground">{label}</span>
      <input className={inputCls} value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} />
    </label>
  );
}

/** Editable LLM reply with one-click, confirm-gated posting to the post's channel. */
function ReplyCard({ entry, reply }: { entry: Entry; reply: Reply }) {
  const [text, setText] = useState(reply.message);
  const [confirm, setConfirm] = useState(false);
  const post = usePostReply(entry.id);
  const draft = useSaveReplyDraft(entry.id);

  const postable = (entry.channel === "linkedin" || entry.channel === "x") && !!entry.url;
  const edited = text.trim() !== reply.message.trim();

  function save() {
    if (!text.trim() || !edited) return;
    draft.mutate(text.trim(), {
      onSuccess: () => toast.success("Draft saved"),
      onError: (e) => toast.error("Could not save draft", { description: errMsg(e) }),
    });
  }
  function publish() {
    if (!text.trim() || !confirm || !postable) return;
    post.mutate(edited ? text.trim() : undefined, {
      onSuccess: (r) => {
        toast.success("Reply posted", { description: r.post_status ?? "posted" });
        setConfirm(false);
      },
      onError: (e) => toast.error("Post failed", { description: errMsg(e) }),
    });
  }

  return (
    <SectionCard
      title="Customer reply"
      tone="good"
      icon={<MessageSquareReply className="h-4 w-4" />}
      action={reply.posted
        ? <Chip tone="good"><Check className="mr-1 h-3 w-3" />posted</Chip>
        : <Chip tone="warn">not posted</Chip>}
    >
      <div className="space-y-2.5">
        <textarea
          className={cn(inputCls, "min-h-[120px] py-2 leading-relaxed")}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-muted-foreground/70">
          <span>{reply.model}</span>
          {reply.posted && reply.posted_at && <span>· posted {fmtDateTime(reply.posted_at)}</span>}
          {reply.posted && reply.post_status && <span>· {reply.post_status}</span>}
        </div>

        <div className="flex flex-wrap items-center gap-3 border-t border-border/60 pt-3">
          {postable ? (
            <label className="flex items-center gap-2 text-sm text-warn">
              <input type="checkbox" checked={confirm} onChange={(e) => setConfirm(e.target.checked)} className="h-4 w-4 rounded border-border" />
              I approve posting this public reply
            </label>
          ) : (
            <span className="text-xs text-muted-foreground">
              {entry.channel === "email"
                ? "Email channel — send this reply from your mail tool."
                : "No post URL — can't post on the channel."}
            </span>
          )}
          <div className="ml-auto flex items-center gap-2">
            <Button variant="outline" size="sm" disabled={draft.isPending || !edited || !text.trim()} onClick={save}>
              {draft.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Pencil className="h-3.5 w-3.5" />} Save draft
            </Button>
            {postable && (
              <Button size="sm" disabled={post.isPending || !confirm || !text.trim()} onClick={publish}>
                {post.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
                {reply.posted ? "Post again" : "Post reply"}
              </Button>
            )}
          </div>
        </div>
      </div>
    </SectionCard>
  );
}

/** Identity resolution: read-only when identified; candidate-pick + manual-entry actions when not. */
function IdentityCard({ resolution, entryId }: { resolution?: IdentityResolution | null; entryId: string }) {
  const resolveManual = useResolveManual(entryId);
  const [open, setOpen] = useState(false);
  const [usingLead, setUsingLead] = useState<string | null>(null);
  const [form, setForm] = useState({ lead_id: "", policy_no: "", registration_number: "", insured_name: "", product: "" });

  const identified = !!resolution?.identified;
  const pending = resolveManual.isPending;

  function pick(leadId: string) {
    setUsingLead(leadId);
    resolveManual.mutate(
      { lead_id: leadId },
      {
        onSuccess: () => toast.success("Identity resolved — RCA ran", { description: `lead ${leadId}` }),
        onError: (e) => toast.error("Resolve failed", { description: errMsg(e) }),
        onSettled: () => setUsingLead(null),
      },
    );
  }
  function submitManual() {
    const body: Record<string, string> = {};
    for (const [k, v] of Object.entries(form)) if (v.trim()) body[k] = v.trim();
    if (!Object.keys(body).length) {
      toast.error("Enter a Lead ID or some booking details");
      return;
    }
    resolveManual.mutate(body, {
      onSuccess: () => { toast.success("Identity resolved — RCA ran"); setOpen(false); },
      onError: (e) => toast.error("Resolve failed", { description: errMsg(e) }),
    });
  }

  return (
    <SectionCard
      title="Identity resolution"
      tone={identified ? "good" : "warn"}
      icon={<UserSearch className="h-4 w-4" />}
      action={resolution ? <Chip tone={identified ? "good" : "warn"}>{identified ? "identified" : "needs review"}</Chip> : undefined}
    >
      {resolution ? (
        <div className="space-y-3">
          <div className="flex items-center gap-3 text-xs text-muted-foreground">confidence <ConfidenceMeter value={resolution.confidence} /></div>
          {resolution.candidates.length ? (
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead>Lead</TableHead><TableHead>Name</TableHead><TableHead>Product</TableHead>
                    <TableHead>Score</TableHead><TableHead>Matched on</TableHead>
                    {!identified && <TableHead className="text-right">Action</TableHead>}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {resolution.candidates.map((c, i) => (
                    <TableRow key={i} className="hover:bg-transparent">
                      <TableCell className="mono">{c.lead_id || c.customer_id || "—"}</TableCell>
                      <TableCell>{c.insured_name || "—"}</TableCell>
                      <TableCell>{c.product || "—"}</TableCell>
                      <TableCell className="num">{c.score.toFixed(2)}</TableCell>
                      <TableCell className="text-xs text-muted-foreground">{c.matched_on.join(", ") || "—"}</TableCell>
                      {!identified && (
                        <TableCell className="text-right">
                          <Button
                            size="sm" variant="outline" className="h-7"
                            disabled={pending || !c.lead_id}
                            onClick={() => c.lead_id && pick(c.lead_id)}
                          >
                            {usingLead === c.lead_id ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Check className="h-3.5 w-3.5" />}
                            Use &amp; run RCA
                          </Button>
                        </TableCell>
                      )}
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          ) : <EmptyState>No candidates.</EmptyState>}

          {!identified && (
            <div className="flex flex-wrap items-center gap-2 border-t border-border/60 pt-3">
              <span className="text-xs text-muted-foreground">Pick a candidate above, or</span>
              <Button size="sm" variant="secondary" className="ml-auto h-7" disabled={pending} onClick={() => setOpen(true)}>
                <Pencil className="h-3.5 w-3.5" /> Enter details manually
              </Button>
            </div>
          )}
        </div>
      ) : <EmptyState>Identity not resolved.</EmptyState>}

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Resolve identity manually</DialogTitle>
            <DialogDescription>Provide a Lead ID, or booking details we'll match to a lead. Resolving runs RCA on the matched lead.</DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <ManualField label="Lead ID" value={form.lead_id} onChange={(v) => setForm({ ...form, lead_id: v })} placeholder="e.g. 1014060140" />
            <div className="text-center text-[11px] uppercase tracking-wide text-muted-foreground/70">— or booking details —</div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <ManualField label="Policy no" value={form.policy_no} onChange={(v) => setForm({ ...form, policy_no: v })} />
              <ManualField label="Vehicle reg" value={form.registration_number} onChange={(v) => setForm({ ...form, registration_number: v })} />
              <ManualField label="Insured name" value={form.insured_name} onChange={(v) => setForm({ ...form, insured_name: v })} />
              <label className="block space-y-1.5">
                <span className="text-xs font-medium text-muted-foreground">Product</span>
                <Select value={form.product || "any"} onValueChange={(v) => setForm({ ...form, product: v === "any" ? "" : v })}>
                  <SelectTrigger className="h-9 text-sm"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="any">Any</SelectItem>
                    <SelectItem value="Health">Health</SelectItem>
                    <SelectItem value="Motor">Motor</SelectItem>
                    <SelectItem value="TwoWheeler">Two-wheeler</SelectItem>
                    <SelectItem value="Other">Other</SelectItem>
                  </SelectContent>
                </Select>
              </label>
            </div>
          </div>
          <DialogFooter>
            <DialogClose asChild><Button variant="ghost" size="sm">Cancel</Button></DialogClose>
            <Button size="sm" disabled={pending} onClick={submitManual}>
              {pending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />} Resolve &amp; run RCA
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </SectionCard>
  );
}

// Assemble the (dummy) handoff email — full case info + RCA when available.
function buildHandoffEmail(d: CaseDetailT, poc: BuPoc, product: string | null): { subject: string; body: string } {
  const { entry, classification, rca } = d;
  const who = entry.author_name || entry.author_handle;
  const subject = `[${poc.bu}] Escalation handoff — ${classification?.classification ?? "case"} · ${who}`;
  const content = entry.content || "";
  const lines = [
    `To: ${poc.poc_email} (${poc.poc_name} · ${poc.bu} BU)`,
    "",
    `Case ${entry.id}`,
    `Author:   ${who} · ${entry.channel}`,
    `Category: ${classification?.classification ?? "—"}    Priority: ${d.priority_band ?? "—"}${d.priority_score != null ? ` (${d.priority_score})` : ""}`,
    `Product:  ${product ?? "—"}    Routed to: ${poc.bu}`,
    "",
    "Mention:",
    content.slice(0, 600) + (content.length > 600 ? " …" : ""),
  ];
  if (rca) {
    const r = rca.result;
    lines.push(
      "",
      `— Root cause analysis (lead ${rca.lead_id}) —`,
      `Issue:   ${r.issue_type ?? "—"}${r.sub_issue_type ? ` / ${r.sub_issue_type}` : ""}    Insurer: ${r.insurer ?? "—"}`,
      `Root cause: ${r.root_cause || r.case_summary || "—"}`,
      `Current standing: ${r.current_standing || "—"}`,
      `Identified gaps: ${r.identified_gaps.length} · Timeline events: ${r.events.length}`,
    );
  } else {
    lines.push("", "RCA: not yet available for this case.");
  }
  return { subject, body: lines.join("\n") };
}

/** "Route to BU POC" — resolves the owning BU + POC and previews a dummy handoff email. UI-only. */
function RouteToPocButton({ d, product, routed, onRouted }: {
  d: CaseDetailT; product: string | null; routed: boolean; onRouted: (v: boolean) => void;
}) {
  const [open, setOpen] = useState(false);
  const { poc } = routePoc(d.entry.content, product);
  const { subject, body } = buildHandoffEmail(d, poc, product);

  function send() {
    onRouted(true);
    toast.success(`Routed to ${poc.bu} POC`, { description: `${poc.poc_name} · ${poc.poc_email}` });
    setOpen(false);
  }

  return (
    <>
      <Button variant="outline" size="sm" onClick={() => setOpen(true)}>
        {routed ? <Check className="h-3.5 w-3.5" /> : <Building2 className="h-3.5 w-3.5" />}
        {routed ? `Routed to ${poc.bu}` : `Route to ${poc.bu} POC`}
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Route case to {poc.bu} BU POC</DialogTitle>
            <DialogDescription>Hands off the full case detail and RCA to the owning business unit. Sending is a demo for now — no email actually leaves the system.</DialogDescription>
          </DialogHeader>
          <div className="space-y-3 text-sm">
            <div className="rounded-lg border border-border/60 bg-muted/30 p-3">
              <div className="flex items-center gap-2">
                <Building2 className="h-4 w-4 text-brand" />
                <span className="font-semibold">{poc.poc_name}</span>
                <Chip tone="brand" className="ml-auto">{poc.bu}</Chip>
              </div>
              <div className="mono mt-0.5 text-xs text-muted-foreground">{poc.poc_email}</div>
            </div>

            <div>
              <div className="mb-1 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                <Mail className="h-3 w-3" /> Email preview
              </div>
              <div className="rounded-lg border border-border/60 bg-muted/30 p-3">
                <div className="text-[11px] text-muted-foreground">Subject</div>
                <div className="text-[13px] font-medium">{subject}</div>
                <pre className="mono mt-2 max-h-56 overflow-auto whitespace-pre-wrap border-t border-border/50 pt-2 text-[11.5px] leading-relaxed text-muted-foreground">{body}</pre>
              </div>
            </div>

            <div>
              <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">BU routing directory (sample)</div>
              <div className="divide-y divide-border/50 overflow-hidden rounded-lg border border-border/60">
                {BU_POCS.map((p) => (
                  <div key={p.bu} className={cn("flex items-center justify-between gap-3 px-3 py-1.5 text-xs", p.bu === poc.bu && "bg-primary/5")}>
                    <span className={cn("font-medium", p.bu === poc.bu && "text-primary")}>{p.bu}</span>
                    <span className="mono text-[11px] text-muted-foreground">{p.poc_email}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
          <DialogFooter>
            <DialogClose asChild><Button variant="ghost" size="sm">Cancel</Button></DialogClose>
            <Button size="sm" onClick={send}><Send className="h-3.5 w-3.5" /> Send to POC</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

export default function CaseDetail() {
  const { id } = useParams();
  const { data, isLoading, error } = useCaseDetail(id);
  const [routed, setRouted] = useState(false);

  if (isLoading) return <HeaderSkeleton />;
  if (error || !data) return <EmptyState icon={<Inbox className="h-5 w-5" />}>Case not found.</EmptyState>;

  const d: CaseDetailT = data;
  const { entry, classification, reply, extraction, resolution, rca, trace } = d;
  // BU is driven by product: prefer the resolved booking's product, else what we extracted.
  const product = resolution?.candidates?.[0]?.product || extraction?.product || null;
  const sla = caseSla({ id: entry.id, priority_band: d.priority_band, created_at: entry.created_at, outcome: trace?.outcome });
  const sentiment = entry.metadata?.sentiment as string | undefined;

  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3 }} className="space-y-5">
      <Link to="/cases" className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground">
        <ArrowLeft className="h-3.5 w-3.5" /> Back to cases
      </Link>

      {/* header */}
      <div className="overflow-hidden rounded-2xl border border-border bg-card bg-mesh shadow-lift">
        <div className="flex flex-col gap-4 p-5 lg:flex-row lg:items-start lg:justify-between">
          <div className="flex min-w-0 gap-3">
            <span className="grid h-12 w-12 shrink-0 place-items-center rounded-full bg-primary/10 text-sm font-semibold text-primary">
              {initials(entry.author_name || entry.author_handle)}
            </span>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="num text-xl font-semibold">{entry.author_name || entry.author_handle}</h1>
                <ChannelBadge ch={entry.channel} />
                {sentiment && <SentimentBadge s={sentiment} />}
              </div>
              <div className="mt-0.5 text-xs text-muted-foreground">
                {entry.author_handle}
                {entry.subject ? ` · ${entry.subject}` : ""} · {fmtDateTime(entry.received_at)}
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <CategoryBadge c={classification?.classification} />
                <OutcomeBadge o={trace?.outcome} />
                <PriorityBadge band={d.priority_band} score={d.priority_score} />
                <span className={cn("inline-flex items-center gap-1 text-xs font-medium", sla.open && sla.breached ? "text-bad" : "text-muted-foreground")}>
                  <Clock className="h-3 w-3" />
                  {sla.open ? (sla.breached ? `${fmtDuration(Math.abs(sla.dueInMins ?? 0))} overdue` : `${fmtDuration(sla.dueInMins ?? 0)} to SLA`) : "resolved"}
                </span>
              </div>
            </div>
          </div>
          <div className="flex shrink-0 flex-col items-end gap-3">
            <RouteToPocButton d={d} product={product} routed={routed} onRouted={setRouted} />
            <RadialGauge value={(d.priority_score ?? 0) / 100} label="priority" tone={d.priority_band === "CRITICAL" ? "bad" : d.priority_band === "HIGH" ? "warn" : "info"} size={112} />
          </div>
        </div>
        <div className="border-t border-border/60 bg-background/40 px-5 py-4">
          <p className="whitespace-pre-wrap text-[13px] leading-relaxed text-muted-foreground">{entry.content}</p>
        </div>
      </div>

      <Tabs defaultValue="overview">
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="trace">Agent trace</TabsTrigger>
          <TabsTrigger value="rca">RCA{rca ? "" : " ·"}</TabsTrigger>
          <TabsTrigger value="raw">Raw</TabsTrigger>
        </TabsList>

        {/* OVERVIEW */}
        <TabsContent value="overview" className="mt-4 space-y-5">
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <SectionCard title="Classification" tone="info" icon={<Tags className="h-4 w-4" />} action={classification ? <CategoryBadge c={classification.classification} /> : undefined}>
              {classification ? (
                <div className="space-y-3">
                  <div className="flex items-center gap-3 text-xs text-muted-foreground">confidence <ConfidenceMeter value={classification.confidence} /></div>
                  <p className="text-[13px] text-muted-foreground">{classification.reason}</p>
                  <div className="text-[11px] text-muted-foreground/70">{classification.model}</div>
                </div>
              ) : <EmptyState>Not classified.</EmptyState>}
            </SectionCard>

            {reply ? (
              <ReplyCard key={reply.id} entry={entry} reply={reply} />
            ) : (
              <SectionCard title="Customer reply" tone="good" icon={<MessageSquareReply className="h-4 w-4" />}>
                <EmptyState>No reply generated.</EmptyState>
              </SectionCard>
            )}

            <SectionCard title="Extraction" tone="brand" icon={<ScanText className="h-4 w-4" />}>
              {extraction ? (
                <div className="grid grid-cols-2 gap-4">
                  <Field label="Insured name" value={extraction.insured_name} />
                  <Field label="Insurer" value={extraction.insurer_name} />
                  <Field label="Product" value={extraction.product} />
                  <Field label="Policy no" value={extraction.policy_no} />
                  <Field label="Plan" value={extraction.plan_name} />
                  <Field label="Vehicle reg" value={extraction.vehicle_registration_number} />
                </div>
              ) : <EmptyState>No extraction.</EmptyState>}
            </SectionCard>

            <IdentityCard resolution={resolution} entryId={entry.id} />
          </div>

          <EngagementPanel meta={entry.metadata ?? {}} id={entry.id} />
        </TabsContent>

        {/* TRACE */}
        <TabsContent value="trace" className="mt-4 space-y-5">
          <SectionCard title="Agent graph trace" tone="brand" description={trace ? `run ${trace.run_id.slice(0, 8)} · ${trace.events.length} nodes executed` : "pipeline run"} icon={<GitBranch className="h-4 w-4" />}>
            {trace ? (
              <>
                <GraphFlow events={trace.events} />
                <div className="mt-5 space-y-3 border-t border-border/60 pt-4">
                  {trace.events.map((e, i) => {
                    const m = NODE_META[e.node] ?? { label: e.node, Icon: Circle, tone: "muted" as Tone };
                    return (
                      <div key={i} className="flex gap-3">
                        <span className={cn("mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-full bg-muted", TONE_TEXT[m.tone])}>
                          <m.Icon className="h-3.5 w-3.5" />
                        </span>
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2">
                            <span className="text-[13px] font-semibold">{m.label}</span>
                            <Chip tone={m.tone}>{e.status}</Chip>
                          </div>
                          {e.summary && <div className="mt-0.5 text-xs text-muted-foreground">{e.summary}</div>}
                          <KV data={e.data} />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </>
            ) : (
              <EmptyState icon={<GitBranch className="h-5 w-5" />}>No pipeline run recorded for this entry.</EmptyState>
            )}
          </SectionCard>
        </TabsContent>

        {/* RCA */}
        <TabsContent value="rca" className="mt-4 space-y-4">
          {rca ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card px-4 py-3 shadow-soft">
                <div className="text-sm text-muted-foreground">
                  Root-cause analysis complete — route to the owning business unit.
                </div>
                <RouteToPocButton d={d} product={product} routed={routed} onRouted={setRouted} />
              </div>
              <RcaPanel rca={rca} />
            </>
          ) : (
            <SectionCard title="Root cause analysis" tone="brand" icon={<GitBranch className="h-4 w-4" />}><EmptyState>No RCA was run for this case.</EmptyState></SectionCard>
          )}
        </TabsContent>

        {/* RAW */}
        <TabsContent value="raw" className="mt-4">
          <SectionCard title="Raw entry" description="Channel metadata & references" icon={<FileText className="h-4 w-4" />}>
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <Field label="Entry id" value={<span className="mono text-xs">{entry.id}</span>} />
              <Field label="External id" value={entry.external_id} />
              <Field label="URL" value={entry.url ? <a className="text-primary hover:underline" href={entry.url} target="_blank" rel="noreferrer">link</a> : "—"} />
              <Field label="Received" value={fmtDateTime(entry.received_at)} />
            </div>
            {entry.metadata && Object.keys(entry.metadata).length > 0 && (
              <pre className="mono mt-3 max-h-80 overflow-auto rounded-lg border border-border/60 bg-muted/40 p-3 text-[11.5px] text-muted-foreground">
                {JSON.stringify(entry.metadata, null, 2)}
              </pre>
            )}
          </SectionCard>
        </TabsContent>
      </Tabs>
    </motion.div>
  );
}
