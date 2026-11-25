import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import {
  Activity, AlertTriangle, Ban, BarChart3, Building2, Clock, Inbox, ListTree, Megaphone,
  MessageSquareReply, ShieldCheck, Smile, ThumbsUp, TrendingUp,
} from "lucide-react";
import { useCases, useSummary, useTimeseries } from "@/api/client";
import { PageHeader, SectionCard, EmptyState } from "@/components/common";
import { StatCard, KpiStrip, MiniStat } from "@/components/stat";
import { BarList, Meter } from "@/components/bars";
import { Donut, Heatmap, RadialGauge, TrendArea } from "@/components/viz";
import {
  CategoryBadge, ChannelBadge, DataBadge, OutcomeBadge, PriorityBadge, TONE_FILL, catTone, type Tone,
} from "@/components/badges";
import { fmtDuration, fmtNum, fmtRelative } from "@/lib/format";
import { weekOverWeek } from "@/lib/stats";
import { inferBUIssue, resolveBU, riskFlags } from "@/lib/bu";
import { cn } from "@/lib/utils";
import { caseSla, mockKpis, sentimentBreakdown, topPlatforms } from "@/mock";
import type { CaseRow } from "@/types";

const pctFmt = (n: number) => `${Math.round(n * 100)}%`;
const initials = (s: string) => s.replace(/[^a-zA-Z ]/g, "").trim().split(/\s+/).slice(0, 2).map((w) => w[0]?.toUpperCase()).join("") || "·";

const VOL_SERIES = [
  { key: "complaint", label: "Complaints", tone: "bad" as Tone },
  { key: "query", label: "Queries", tone: "info" as Tone },
  { key: "appreciation", label: "Appreciation", tone: "good" as Tone },
  { key: "other", label: "Other", tone: "muted" as Tone },
];
const BANDS = ["CRITICAL", "HIGH", "MEDIUM", "LOW"];

export default function Dashboard() {
  const summary = useSummary();
  const ts = useTimeseries(30);
  const recent = useCases({ sort: "created", limit: 9 });
  const top = useCases({ sort: "priority", limit: 200 });
  const complaints = useCases({ category: "COMPLAINT", limit: 200 });

  const [buFilter, setBuFilter] = useState<string | null>(null);

  const s = summary.data;
  const points = ts.data ?? [];

  const vol = points.map((p) => {
    const row: Record<string, number | string> = { day: p.day.slice(5), complaint: 0, query: 0, appreciation: 0, other: 0 };
    for (const [k, v] of Object.entries(p.by_category)) {
      if (k === "COMPLAINT") row.complaint = v;
      else if (k === "QUERY") row.query = v;
      else if (k === "APPRECIATION") row.appreciation = v;
      else row.other = (row.other as number) + v;
    }
    return row;
  });
  const totals = points.map((p) => p.total);
  const complaintDaily = points.map((p) => p.by_category.COMPLAINT ?? 0);
  const apprDaily = points.map((p) => p.by_category.APPRECIATION ?? 0);
  const spamDaily = points.map((p) => p.by_category.SPAM ?? 0);
  const repliedDaily = points.map((p) => (p.by_category.APPRECIATION ?? 0) + (p.by_category.FEEDBACK ?? 0) + (p.by_category.LEAD ?? 0));
  const totalWow = weekOverWeek(totals);
  const complaintWow = weekOverWeek(complaintDaily);

  const kpis = useMemo(() => mockKpis(), []);
  const sent = useMemo(() => sentimentBreakdown(), []);

  const heatmap = useMemo(() => {
    const rows = top.data ?? [];
    const cats = Array.from(new Set(rows.map((r) => r.category).filter(Boolean))) as string[];
    const matrix = cats.map((cat) => BANDS.map((b) => rows.filter((r) => r.category === cat && r.priority_band === b).length));
    return { cats, matrix };
  }, [top.data]);

  // Escalations by BU + recurring issues — keyword-inferred client-side from real COMPLAINT cases.
  const buData = useMemo(() => {
    const rows = complaints.data ?? [];
    const total = rows.length || 1;
    const map: Record<string, { bu: string; complaints: number; critical: number }> = {};
    for (const r of rows) {
      const bu = resolveBU(r.content, r.product);
      if (!map[bu]) map[bu] = { bu, complaints: 0, critical: 0 };
      map[bu].complaints++;
      if (riskFlags(r.content).length > 0) map[bu].critical++;
    }
    return Object.values(map)
      .map((b) => ({ ...b, pct: Math.round((b.complaints / total) * 100) }))
      .sort((a, b) => b.pct - a.pct);
  }, [complaints.data]);
  const buPctSum = buData.reduce((a, b) => a + b.pct, 0);

  const recurring = useMemo(() => {
    const rows = (complaints.data ?? []).filter((r) => !buFilter || resolveBU(r.content, r.product) === buFilter);
    const map: Record<string, Record<string, number>> = {};
    for (const r of rows) {
      const bu = resolveBU(r.content, r.product);
      const sub = inferBUIssue(bu, r.content);
      if (!map[bu]) map[bu] = {};
      map[bu][sub] = (map[bu][sub] ?? 0) + 1;
    }
    return Object.entries(map)
      .map(([bu, subs]) => ({
        bu,
        total: Object.values(subs).reduce((a, b) => a + b, 0),
        issues: Object.entries(subs).map(([sub, count]) => ({ sub, count })).sort((a, b) => b.count - a.count),
      }))
      .sort((a, b) => b.total - a.total);
  }, [complaints.data, buFilter]);

  const catBars = s
    ? Object.entries(s.by_category).sort((a, b) => b[1] - a[1]).map(([k, v]) => ({ label: k.toLowerCase(), value: v, tone: catTone(k) }))
    : [];
  const insurerBars = s
    ? Object.entries(s.by_insurer).sort((a, b) => b[1] - a[1]).slice(0, 6).map(([k, v]) => ({ label: k, value: v }))
    : [];
  const sentDonut = [
    { name: "Positive", value: sent.positive, tone: "good" as Tone },
    { name: "Neutral", value: sent.neutral, tone: "muted" as Tone },
    { name: "Negative", value: sent.negative, tone: "bad" as Tone },
  ];

  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3 }} className="space-y-6">
      <PageHeader title="Operations overview" subtitle="Live escalation pipeline across email, LinkedIn & X · last 30 days" />

      {/* mention KPIs */}
      <KpiStrip className="items-start">
        <StatCard label="Total mentions" value={s?.total ?? 0} tone="brand" icon={<Inbox className="h-4 w-4" />} spark={totals} delta={s ? totalWow.delta : undefined} deltaLabel="vs prev. 7 days" />
        <StatCard label="Complaints" value={s?.by_category.COMPLAINT ?? 0} tone="bad" icon={<AlertTriangle className="h-4 w-4" />} spark={complaintDaily} delta={s ? complaintWow.delta : undefined} invertDelta deltaLabel="vs prev. 7 days" />
        <StatCard label="Appreciation" value={s?.by_category.APPRECIATION ?? 0} tone="good" icon={<ThumbsUp className="h-4 w-4" />} spark={apprDaily} />
        <StatCard label="L1 queries" value={s?.by_outcome.replied ?? 0} tone="info" icon={<MessageSquareReply className="h-4 w-4" />} spark={repliedDaily} sub="auto-replied" />
        <StatCard label="Spam" value={s?.by_category.SPAM ?? 0} tone="muted" icon={<Ban className="h-4 w-4" />} spark={spamDaily} />
        <TopPlatformCard />
      </KpiStrip>

      {/* inbound volume timeline */}
      <SectionCard title="Inbound volume" tone="info" description="Entries per day, stacked by category" icon={<BarChart3 className="h-4 w-4" />}>
        {vol.length ? <TrendArea data={vol} series={VOL_SERIES} stacked height={244} /> : <EmptyState>No volume yet.</EmptyState>}
        <Legend />
      </SectionCard>

      {/* escalations by BU + recurring issues (keyword-inferred from complaints) */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <BuEscalations
          data={buData}
          pctSum={buPctSum}
          active={buFilter}
          onSelect={(bu) => setBuFilter((cur) => (cur === bu ? null : bu))}
        />
        <RecurringIssues groups={recurring} buFilter={buFilter} onClear={() => setBuFilter(null)} loading={complaints.isLoading} />
      </div>

      {/* live feed + priority queue */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <SectionCard
          className="lg:col-span-2"
          title="Live activity"
          tone="info"
          description="Most recent inbound entries"
          icon={<Activity className="h-4 w-4" />}
          action={<Link to="/cases" className="text-xs font-medium text-primary hover:underline">View all →</Link>}
          contentClassName="p-0"
        >
          {recent.data?.length ? (
            <div className="divide-y divide-border/60">{recent.data.map((c) => <FeedRow key={c.id} c={c} />)}</div>
          ) : (
            <EmptyState icon={<Inbox className="h-5 w-5" />}>No entries yet. Run the pipeline to populate.</EmptyState>
          )}
        </SectionCard>
        <SectionCard title="Priority queue" tone="warn" description="Highest-scoring open cases" icon={<TrendingUp className="h-4 w-4" />} contentClassName="space-y-2">
          {top.data?.length ? (
            top.data.slice(0, 6).map((c) => (
              <Link key={c.id} to={`/cases/${c.id}`} className="block rounded-lg border border-border/60 p-2.5 transition-colors hover:border-primary/40 hover:bg-primary/5">
                <div className="flex items-center justify-between gap-2">
                  <PriorityBadge band={c.priority_band} score={c.priority_score} />
                  <CategoryBadge c={c.category} />
                </div>
                <div className="mt-1.5 line-clamp-2 text-xs text-muted-foreground">{c.content}</div>
                <div className="mt-1 text-[11px] text-muted-foreground/80">{c.author_name || c.author_handle}</div>
              </Link>
            ))
          ) : (
            <EmptyState>Nothing queued.</EmptyState>
          )}
        </SectionCard>
      </div>

      {/* service levels + sentiment + channels */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <SectionCard title="Service levels" tone="good" description="Response & satisfaction" icon={<Clock className="h-4 w-4" />} action={<DataBadge />}>
          <div className="flex items-center justify-around gap-2">
            <RadialGauge value={kpis.slaCompliance.value / 100} label="SLA met" tone="good" size={120} />
            <RadialGauge value={kpis.csat.value / 100} label="CSAT" tone="brand" size={120} />
          </div>
          <div className="mt-3 grid grid-cols-2 gap-2">
            <MiniStat label="Avg first response" value={fmtDuration(kpis.frtMins.value)} tone="info" />
            <MiniStat label="Avg resolution" value={`${kpis.resolutionHours.value}h`} tone="warn" />
          </div>
        </SectionCard>
        <SectionCard title="Sentiment mix" tone="brand" description="Across social mentions" icon={<Smile className="h-4 w-4" />} action={<DataBadge />}>
          <Donut data={sentDonut} centerValue={pctFmt(sent.positive / Math.max(1, sent.positive + sent.neutral + sent.negative))} centerLabel="positive" />
        </SectionCard>
        <SectionCard title="Channel mix" tone="info" description="Where mentions originate" icon={<BarChart3 className="h-4 w-4" />}>
          {s ? <BarList data={Object.entries(s.by_channel).map(([k, v]) => ({ label: k, value: v }))} tone="info" /> : <EmptyState>No data.</EmptyState>}
        </SectionCard>
      </div>

      {/* heatmap + insurers */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <SectionCard className="lg:col-span-2" title="Risk heatmap" tone="bad" description="Category × priority band" icon={<ShieldCheck className="h-4 w-4" />}>
          {heatmap.cats.length ? (
            <Heatmap rowLabels={heatmap.cats.map((c) => c.toLowerCase())} colLabels={BANDS} matrix={heatmap.matrix} tone="bad" />
          ) : (
            <EmptyState>No classified cases yet.</EmptyState>
          )}
        </SectionCard>
        <SectionCard title="Top insurers" tone="warn" description="By mention volume" icon={<ShieldCheck className="h-4 w-4" />}>
          {insurerBars.length ? <BarList data={insurerBars} tone="warn" /> : <EmptyState>No extractions yet.</EmptyState>}
        </SectionCard>
      </div>
    </motion.div>
  );
}

function Legend() {
  return (
    <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1">
      {VOL_SERIES.map((s) => (
        <span key={s.key} className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
          <span className={`h-2 w-2 rounded-full ${TONE_FILL[s.tone]}`} />
          {s.label}
        </span>
      ))}
    </div>
  );
}

function FeedRow({ c }: { c: CaseRow }) {
  const sla = caseSla(c);
  return (
    <Link to={`/cases/${c.id}`} className="flex items-start gap-3 px-5 py-3 transition-colors hover:bg-muted/50">
      <span className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-full bg-primary/10 text-[11px] font-semibold text-primary">
        {initials(c.author_name || c.author_handle)}
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="truncate text-sm font-medium">{c.author_name || c.author_handle}</span>
          <ChannelBadge ch={c.channel} withLabel={false} />
          <CategoryBadge c={c.category} />
          {sla.open && sla.breached && <span className="text-[10px] font-medium text-bad">SLA overdue</span>}
        </div>
        <div className="mt-0.5 line-clamp-1 text-xs text-muted-foreground">{c.content}</div>
      </div>
      <div className="flex shrink-0 flex-col items-end gap-1">
        <OutcomeBadge o={c.outcome} />
        <span className="text-[10.5px] text-muted-foreground/80">{fmtRelative(c.created_at)}</span>
      </div>
    </Link>
  );
}

// Top platform — sample social-listening breakdown (the live pipeline only ingests email/LinkedIn/X).
function TopPlatformCard() {
  const platforms = topPlatforms();
  const top = platforms[0];
  const max = Math.max(1, ...platforms.map((p) => p.count));
  return (
    <div className="glass-card rounded-xl p-4">
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
          <Megaphone className="h-3.5 w-3.5" /> Top platform
        </span>
        <DataBadge />
      </div>
      <div className="mt-2 flex items-baseline gap-2">
        <span className="num text-2xl font-semibold leading-none">{top?.platform ?? "—"}</span>
        <span className="text-xs text-muted-foreground">{top ? fmtNum(top.count) : ""}</span>
      </div>
      <div className="mt-3 space-y-1.5">
        {platforms.map((p, i) => (
          <div key={p.platform} className="flex items-center gap-2">
            <span className="w-24 shrink-0 truncate text-[11px] text-muted-foreground" title={p.platform}>{p.platform}</span>
            <Meter value={(p.count / max) * 100} tone={i === 0 ? "brand" : "muted"} />
            <span className="num w-12 shrink-0 text-right text-[11px] tabular-nums text-muted-foreground">{fmtNum(p.count)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

type BuRow = { bu: string; complaints: number; critical: number; pct: number };

function BuEscalations({ data, pctSum, active, onSelect }: {
  data: BuRow[]; pctSum: number; active: string | null; onSelect: (bu: string) => void;
}) {
  return (
    <SectionCard
      title="Escalations by BU"
      tone="bad"
      description={`Share of complaints (keyword-inferred)${data.length ? ` · totals ${pctSum}%` : ""}`}
      icon={<Building2 className="h-4 w-4" />}
    >
      {data.length ? (
        <>
          <div className="space-y-1">
            {data.map((b) => {
              const isActive = active === b.bu;
              const tone: Tone = b.pct > 25 ? "bad" : b.pct > 15 ? "warn" : "info";
              return (
                <button
                  key={b.bu}
                  onClick={() => onSelect(b.bu)}
                  className={cn(
                    "grid w-full grid-cols-[88px_1fr_auto] items-center gap-3 rounded-lg px-2 py-1.5 text-left transition-colors",
                    isActive ? "bg-primary/10 ring-1 ring-primary/30" : "hover:bg-muted/60",
                  )}
                >
                  <span className={cn("truncate text-xs font-medium", isActive && "text-primary")} title={b.bu}>{b.bu}</span>
                  <Meter value={b.pct} tone={tone} />
                  <span className="flex items-center justify-end gap-1.5">
                    <span className="num text-xs font-semibold tabular-nums">{b.pct}%</span>
                    {b.critical > 0 && <span className={cn("h-1.5 w-1.5 rounded-full", TONE_FILL.bad)} title={`${b.critical} with risk signals`} />}
                  </span>
                </button>
              );
            })}
          </div>
          <p className="mt-3 text-[11px] text-muted-foreground">Click a BU to filter recurring issues →</p>
        </>
      ) : (
        <EmptyState>No complaint data yet.</EmptyState>
      )}
    </SectionCard>
  );
}

type IssueGroup = { bu: string; total: number; issues: { sub: string; count: number }[] };

function RecurringIssues({ groups, buFilter, onClear, loading }: {
  groups: IssueGroup[]; buFilter: string | null; onClear: () => void; loading?: boolean;
}) {
  return (
    <SectionCard
      title="Recurring issues"
      tone="warn"
      description={buFilter ? `${buFilter} — by issue type` : "By BU · specific issue breakdown"}
      icon={<ListTree className="h-4 w-4" />}
      action={buFilter ? (
        <button onClick={onClear} className="text-xs font-medium text-primary hover:underline">Clear</button>
      ) : undefined}
    >
      {groups.length ? (
        <div className="space-y-4">
          {groups.slice(0, buFilter ? 1 : 4).map((g) => {
            const max = Math.max(1, ...g.issues.map((i) => i.count));
            return (
              <div key={g.bu}>
                <div className="mb-1.5 flex items-center justify-between text-xs font-semibold">
                  <span>{g.bu}</span>
                  <span className="num text-muted-foreground">{g.total}</span>
                </div>
                <div className="space-y-1.5">
                  {g.issues.slice(0, buFilter ? 8 : 3).map((iss, idx) => (
                    <div key={iss.sub}>
                      <div className="mb-1 flex items-center justify-between gap-2">
                        <span className="truncate text-[11px] text-muted-foreground" title={iss.sub}>{iss.sub}</span>
                        <span className="num text-[11px] font-medium tabular-nums text-muted-foreground">{iss.count}</span>
                      </div>
                      <Meter value={(iss.count / max) * 100} tone={idx === 0 ? "bad" : "info"} />
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <EmptyState>{loading ? "Loading…" : "No complaint data for this selection."}</EmptyState>
      )}
    </SectionCard>
  );
}
