import { useMemo, useState } from "react";
import { motion } from "framer-motion";
import { BarChart3, Building2, GitBranch, MapPin, ShieldAlert, Smile } from "lucide-react";
import { useCases, useSummary, useTimeseries } from "@/api/client";
import { PageHeader, SectionCard, EmptyState } from "@/components/common";
import { StatCard, MiniStat } from "@/components/stat";
import { BarList } from "@/components/bars";
import { Donut, FunnelSteps, Heatmap, RadialGauge, TrendArea } from "@/components/viz";
import { DataBadge, bandTone, catTone, type Tone } from "@/components/badges";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { sum, weekOverWeek } from "@/lib/stats";
import { sentimentTrend, geoDistribution } from "@/mock";

const pctFmt = (n: number) => `${Math.round(n * 100)}%`;
const CYCLE: Tone[] = ["brand", "info", "good", "warn", "bad", "muted"];
const BANDS = ["CRITICAL", "HIGH", "MEDIUM", "LOW"];
const CHAN_TONE: Record<string, Tone> = { email: "info", linkedin: "brand", x: "muted" };
const VOL_SERIES = [
  { key: "complaint", label: "Complaints", tone: "bad" as Tone },
  { key: "query", label: "Queries", tone: "info" as Tone },
  { key: "appreciation", label: "Appreciation", tone: "good" as Tone },
  { key: "other", label: "Other", tone: "muted" as Tone },
];
const SENT_SERIES = [
  { key: "positive", label: "Positive", tone: "good" as Tone },
  { key: "neutral", label: "Neutral", tone: "muted" as Tone },
  { key: "negative", label: "Negative", tone: "bad" as Tone },
];

export default function Analytics() {
  const [days, setDays] = useState("30");
  const n = Number(days);
  const summary = useSummary();
  const ts = useTimeseries(n);
  const top = useCases({ sort: "priority", limit: 200 });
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
  const wow = weekOverWeek(totals);
  const peak = Math.max(0, ...totals);
  const avgDay = totals.length ? Math.round(sum(totals) / totals.length) : 0;

  const sent = useMemo(() => sentimentTrend(n), [n]);
  const sentTotals = sent.reduce((a, d) => ({ positive: a.positive + d.positive, neutral: a.neutral + d.neutral, negative: a.negative + d.negative }), { positive: 0, neutral: 0, negative: 0 });
  const geo = useMemo(() => geoDistribution(), []);

  const heatmap = useMemo(() => {
    const rows = top.data ?? [];
    const cats = Array.from(new Set(rows.map((r) => r.category).filter(Boolean))) as string[];
    return { cats, matrix: cats.map((c) => BANDS.map((b) => rows.filter((r) => r.category === c && r.priority_band === b).length)) };
  }, [top.data]);

  if (summary.isLoading) return <PageHeader title="Analytics" subtitle="Loading…" />;
  if (!s) return <EmptyState>No data yet.</EmptyState>;

  const catBars = Object.entries(s.by_category).sort((a, b) => b[1] - a[1]).map(([k, v]) => ({ label: k.toLowerCase(), value: v, tone: catTone(k) }));
  const outcomeBars = Object.entries(s.by_outcome).sort((a, b) => b[1] - a[1]).map(([k, v]) => ({ label: k.replace(/_/g, " "), value: v }));
  const bandBars = BANDS.filter((b) => s.by_band[b] != null).map((b) => ({ label: b, value: s.by_band[b], tone: bandTone(b) }));
  const insurerBars = Object.entries(s.by_insurer).sort((a, b) => b[1] - a[1]).slice(0, 10).map(([k, v]) => ({ label: k, value: v }));
  const productDonut = Object.entries(s.by_product).map(([k, v], i) => ({ name: k, value: v, tone: CYCLE[i % CYCLE.length] }));
  const channelDonut = Object.entries(s.by_channel).map(([k, v]) => ({ name: k, value: v, tone: CHAN_TONE[k] ?? "muted" }));
  const geoBars = geo.map((g) => ({ label: g.region, value: g.value }));
  const funnel = [
    { label: "Ingested", value: s.total, tone: "info" as Tone },
    { label: "Classified", value: sum(Object.values(s.by_category)), tone: "brand" as Tone },
    { label: "Routed to resolution", value: (s.by_category.COMPLAINT ?? 0) + (s.by_category.QUERY ?? 0) + (s.by_category.OTHER ?? 0), tone: "info" as Tone },
    { label: "Identified", value: Math.round(s.identified_rate * ((s.by_category.COMPLAINT ?? 0) + (s.by_category.QUERY ?? 0) + (s.by_category.OTHER ?? 0))), tone: "warn" as Tone },
    { label: "RCA complete", value: s.rca_count, tone: "good" as Tone },
  ];

  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3 }} className="space-y-5">
      <PageHeader
        title="Analytics"
        subtitle="Trends & breakdowns across the escalation pipeline"
        actions={
          <Select value={days} onValueChange={setDays}>
            <SelectTrigger className="h-9 w-[140px] text-sm"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="7">Last 7 days</SelectItem>
              <SelectItem value="30">Last 30 days</SelectItem>
              <SelectItem value="90">Last 90 days</SelectItem>
            </SelectContent>
          </Select>
        }
      />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <StatCard label="Total entries" value={s.total} tone="brand" spark={totals} delta={wow.delta} deltaLabel="WoW" />
        <StatCard label="Reply rate" value={s.reply_rate} format={pctFmt} tone="good" />
        <StatCard label="Identified" value={s.identified_rate} format={pctFmt} tone="info" />
        <StatCard label="RCA completed" value={s.rca_count} tone="brand" />
        <StatCard label="Critical / High" value={s.critical} tone="bad" />
        <StatCard label="Avg / day" value={avgDay} tone="muted" sub={`peak ${peak}`} />
      </div>

      <Tabs defaultValue="volume">
        <TabsList className="flex-wrap">
          <TabsTrigger value="volume">Volume &amp; trends</TabsTrigger>
          <TabsTrigger value="risk">Risk &amp; priority</TabsTrigger>
          <TabsTrigger value="insurers">Insurers &amp; products</TabsTrigger>
          <TabsTrigger value="sentiment">Sentiment</TabsTrigger>
          <TabsTrigger value="channels">Channels</TabsTrigger>
        </TabsList>

        <TabsContent value="volume" className="mt-4 space-y-5">
          <SectionCard title="Inbound volume by category" tone="info" description={`Stacked daily volume · last ${n} days`} icon={<BarChart3 className="h-4 w-4" />}>
            {vol.length ? <TrendArea data={vol} series={VOL_SERIES} stacked height={280} /> : <EmptyState>No volume.</EmptyState>}
          </SectionCard>
          <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
            <SectionCard title="By category" tone="brand" icon={<BarChart3 className="h-4 w-4" />}><BarList data={catBars} /></SectionCard>
            <SectionCard title="By outcome" tone="info" icon={<BarChart3 className="h-4 w-4" />}><BarList data={outcomeBars} tone="info" /></SectionCard>
          </div>
          <SectionCard title="Pipeline funnel" tone="brand" description="Entry → classified → identified → RCA" icon={<GitBranch className="h-4 w-4" />}>
            <FunnelSteps steps={funnel} />
          </SectionCard>
        </TabsContent>

        <TabsContent value="risk" className="mt-4 space-y-5">
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
            <SectionCard title="Priority bands" tone="warn" icon={<ShieldAlert className="h-4 w-4" />}><BarList data={bandBars} /></SectionCard>
            <SectionCard className="lg:col-span-2" title="Risk heatmap" tone="bad" description="Category × priority band" icon={<ShieldAlert className="h-4 w-4" />}>
              {heatmap.cats.length ? <Heatmap rowLabels={heatmap.cats.map((c) => c.toLowerCase())} colLabels={BANDS} matrix={heatmap.matrix} tone="bad" /> : <EmptyState>No classified cases.</EmptyState>}
            </SectionCard>
          </div>
        </TabsContent>

        <TabsContent value="insurers" className="mt-4 space-y-5">
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
            <SectionCard className="lg:col-span-2" title="Top insurers" tone="warn" description="By mention volume" icon={<Building2 className="h-4 w-4" />}>
              {insurerBars.length ? <BarList data={insurerBars} tone="warn" /> : <EmptyState>No extractions yet.</EmptyState>}
            </SectionCard>
            <SectionCard title="Product mix" tone="brand" icon={<BarChart3 className="h-4 w-4" />}>
              {productDonut.length ? <Donut data={productDonut} /> : <EmptyState>No data.</EmptyState>}
            </SectionCard>
          </div>
          <SectionCard title="Geographic distribution" tone="info" description="Mentions by region" icon={<MapPin className="h-4 w-4" />} action={<DataBadge />}>
            <BarList data={geoBars} tone="info" />
          </SectionCard>
        </TabsContent>

        <TabsContent value="sentiment" className="mt-4 space-y-5">
          <SectionCard title="Sentiment over time" tone="good" description={`Social mentions · last ${n} days`} icon={<Smile className="h-4 w-4" />} action={<DataBadge />}>
            <TrendArea data={sent} series={SENT_SERIES} stacked height={260} />
          </SectionCard>
          <div className="grid grid-cols-1 gap-5 md:grid-cols-3">
            <SectionCard title="Sentiment mix" tone="good" icon={<Smile className="h-4 w-4" />} action={<DataBadge />}>
              <Donut
                data={[
                  { name: "Positive", value: sentTotals.positive, tone: "good" },
                  { name: "Neutral", value: sentTotals.neutral, tone: "muted" },
                  { name: "Negative", value: sentTotals.negative, tone: "bad" },
                ]}
                centerValue={pctFmt(sentTotals.positive / Math.max(1, sentTotals.positive + sentTotals.neutral + sentTotals.negative))}
                centerLabel="positive"
              />
            </SectionCard>
            <SectionCard className="md:col-span-2" title="Net sentiment" tone="info" description="Positive minus negative, per day" icon={<Smile className="h-4 w-4" />} action={<DataBadge />}>
              <TrendArea data={sent.map((d) => ({ day: d.day, net: d.positive - d.negative }))} series={[{ key: "net", label: "Net", tone: "good" }]} height={220} />
            </SectionCard>
          </div>
        </TabsContent>

        <TabsContent value="channels" className="mt-4 space-y-5">
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
            <SectionCard title="Channel mix" tone="info" icon={<BarChart3 className="h-4 w-4" />}>
              <Donut data={channelDonut} />
            </SectionCard>
            <SectionCard className="lg:col-span-2" title="Resolution rates" tone="brand" description="How the pipeline closes cases" icon={<BarChart3 className="h-4 w-4" />}>
              <div className="flex flex-wrap items-center justify-around gap-4">
                <RadialGauge value={s.reply_rate} label="Reply rate" tone="good" />
                <RadialGauge value={s.identified_rate} label="Identified" tone="info" />
                <RadialGauge value={s.total ? s.rca_count / s.total : 0} label="RCA coverage" tone="brand" />
              </div>
            </SectionCard>
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {Object.entries(s.by_channel).map(([k, v]) => (
              <MiniStat key={k} label={k} value={v} tone={CHAN_TONE[k] ?? "muted"} />
            ))}
          </div>
        </TabsContent>
      </Tabs>
    </motion.div>
  );
}
