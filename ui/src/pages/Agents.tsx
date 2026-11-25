import { useMemo } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { Activity, Bot, Gauge, GitBranch, MessageSquareReply, Tags, Timer, UserCheck } from "lucide-react";
import { useCases, useSummary, useTimeseries } from "@/api/client";
import { PageHeader, SectionCard, EmptyState } from "@/components/common";
import { StatCard } from "@/components/stat";
import { BarList, Meter } from "@/components/bars";
import { Donut, TrendArea } from "@/components/viz";
import { CategoryBadge, DataBadge, OutcomeBadge, catTone, type Tone } from "@/components/badges";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { fmtNum } from "@/lib/format";
import { confidenceHistogram, nodeLatency } from "@/mock";

const pctFmt = (n: number) => `${Math.round(n * 100)}%`;

const NODE_LABEL: Record<string, string> = {
  dedup: "Dedup", classify: "Classifier", extract: "Extractor", resolve: "Resolver", rca: "RCA agent", respond: "Responder",
};

function ConfBlock({ title, seed, tone }: { title: string; seed: string; tone: Tone }) {
  const data = confidenceHistogram(seed).map((d) => ({ label: d.bucket, value: d.count, tone }));
  return (
    <div>
      <div className="mb-2 text-xs font-semibold">{title}</div>
      <BarList data={data} />
    </div>
  );
}

export default function Agents() {
  const summary = useSummary();
  const ts = useTimeseries(30);
  const recent = useCases({ sort: "created", limit: 10 });
  const s = summary.data;

  const latency = useMemo(() => nodeLatency(), []);
  const avgP50 = latency.length ? Math.round(latency.reduce((a, b) => a + b.p50, 0) / latency.length) : 0;
  const maxLat = Math.max(1, ...latency.map((l) => l.p95));
  const throughput = (ts.data ?? []).map((p) => ({ day: p.day.slice(5), processed: p.total }));

  if (summary.isLoading) return <PageHeader title="AI Agents" subtitle="Loading…" />;
  if (!s) return <EmptyState>No data yet.</EmptyState>;

  const classifierDist = Object.entries(s.by_category).sort((a, b) => b[1] - a[1]).map(([k, v]) => ({ name: k.toLowerCase(), value: v, tone: catTone(k) }));

  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3 }} className="space-y-5">
      <PageHeader title="AI Agents" subtitle="LangGraph pipeline performance — classifier, extractor, resolver & RCA" />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <StatCard label="Entries processed" value={s.total} tone="brand" icon={<Activity className="h-4 w-4" />} />
        <StatCard label="Auto-reply rate" value={s.reply_rate} format={pctFmt} tone="good" icon={<MessageSquareReply className="h-4 w-4" />} />
        <StatCard label="Identification rate" value={s.identified_rate} format={pctFmt} tone="info" icon={<UserCheck className="h-4 w-4" />} />
        <StatCard label="RCA completed" value={s.rca_count} tone="brand" icon={<GitBranch className="h-4 w-4" />} />
        <StatCard label="Categories seen" value={Object.keys(s.by_category).length} tone="muted" icon={<Tags className="h-4 w-4" />} />
        <StatCard label="Avg node latency" value={avgP50} format={(x) => `${Math.round(x)}ms`} tone="warn" icon={<Timer className="h-4 w-4" />} sub="p50 · sample" />
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <SectionCard className="lg:col-span-2" title="Throughput" tone="brand" description="Entries processed per day" icon={<Activity className="h-4 w-4" />}>
          {throughput.length ? <TrendArea data={throughput} series={[{ key: "processed", label: "Processed", tone: "brand" }]} height={240} /> : <EmptyState>No runs yet.</EmptyState>}
        </SectionCard>
        <SectionCard title="Classifier output" tone="info" description="Category distribution" icon={<Tags className="h-4 w-4" />}>
          {classifierDist.length ? <Donut data={classifierDist} /> : <EmptyState>No classifications.</EmptyState>}
        </SectionCard>
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <SectionCard title="Per-node latency" tone="warn" description="Median & tail processing time" icon={<Timer className="h-4 w-4" />} action={<DataBadge />}>
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead>Node</TableHead>
                <TableHead className="w-[45%]">p50</TableHead>
                <TableHead className="text-right">p95</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {latency.map((l) => (
                <TableRow key={l.node} className="hover:bg-transparent">
                  <TableCell className="font-medium">{NODE_LABEL[l.node] ?? l.node}</TableCell>
                  <TableCell>
                    <div className="flex items-center gap-2">
                      <Meter value={(l.p50 / maxLat) * 100} tone="info" />
                      <span className="num w-12 shrink-0 text-right text-xs text-muted-foreground">{l.p50}ms</span>
                    </div>
                  </TableCell>
                  <TableCell className="num text-right text-xs text-muted-foreground">{l.p95}ms</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </SectionCard>

        <SectionCard title="Confidence distribution" tone="bad" description="How sure the agents are" icon={<Gauge className="h-4 w-4" />} action={<DataBadge />}>
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-3">
            <ConfBlock title="Classifier" seed="classifier" tone="info" />
            <ConfBlock title="Identity" seed="identity" tone="brand" />
            <ConfBlock title="RCA grounding" seed="rca" tone="bad" />
          </div>
        </SectionCard>
      </div>

      <SectionCard title="Recent runs" tone="info" description="Latest pipeline executions" icon={<Bot className="h-4 w-4" />} contentClassName="p-0">
        {recent.data?.length ? (
          <div className="divide-y divide-border/60">
            {recent.data.map((c) => (
              <Link key={c.id} to={`/cases/${c.id}`} className="flex items-center gap-3 px-5 py-2.5 transition-colors hover:bg-muted/50">
                <CategoryBadge c={c.category} />
                <span className="min-w-0 flex-1 truncate text-sm text-muted-foreground">{c.author_name || c.author_handle} · {c.content}</span>
                {c.has_rca && <span className="shrink-0 text-[11px] text-primary">RCA</span>}
                <OutcomeBadge o={c.outcome} />
              </Link>
            ))}
          </div>
        ) : (
          <EmptyState>No runs yet.</EmptyState>
        )}
      </SectionCard>
    </motion.div>
  );
}
