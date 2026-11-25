import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { Clock, Inbox, Search } from "lucide-react";
import { cn } from "@/lib/utils";
import { PageHeader, EmptyState, LoadingRows } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { CategoryBadge, ChannelBadge, OutcomeBadge, PriorityBadge } from "@/components/badges";
import { PriorityMeter } from "@/components/bars";
import { fmtDuration, fmtRelative } from "@/lib/format";
import { caseSla } from "@/mock";
import { useCases } from "@/api/client";
import type { CaseRow } from "@/types";

const CATS = ["COMPLAINT", "QUERY", "FEEDBACK", "LEAD", "APPRECIATION", "NEWS", "SPAM", "OTHER"];
const BANDS = ["CRITICAL", "HIGH", "MEDIUM", "LOW"];
const CHANNELS = ["email", "linkedin", "x"];
const OUTCOMES = ["rca_complete", "replied", "needs_human", "info_requested", "resolved", "dropped", "duplicate", "pending"];
const OPEN = new Set(["needs_human", "info_requested", "pending"]);

type View = "all" | "attention" | "unresolved" | "complaints";
const VIEWS: { id: View; label: string }[] = [
  { id: "all", label: "All" },
  { id: "attention", label: "Critical & High" },
  { id: "unresolved", label: "Needs action" },
  { id: "complaints", label: "Complaints" },
];

function Facet({ label, value, onChange, options }: { label: string; value: string; onChange: (v: string) => void; options: string[] }) {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger className="h-8 w-[132px] text-xs">
        <SelectValue placeholder={label} />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="all">All {label.toLowerCase()}</SelectItem>
        {options.map((o) => (
          <SelectItem key={o} value={o} className="text-xs">
            {o.replace(/_/g, " ").toLowerCase()}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

function SlaCell({ c }: { c: CaseRow }) {
  const sla = caseSla(c);
  if (!sla.open) {
    return <span className="text-xs text-muted-foreground">{sla.resolutionMins != null ? `in ${fmtDuration(sla.resolutionMins)}` : "—"}</span>;
  }
  const overdue = (sla.dueInMins ?? 0) < 0;
  return (
    <span className={cn("inline-flex items-center gap-1 text-xs font-medium", overdue ? "text-bad" : (sla.dueInMins ?? 0) < 120 ? "text-warn" : "text-muted-foreground")}>
      <Clock className="h-3 w-3" />
      {overdue ? `${fmtDuration(Math.abs(sla.dueInMins ?? 0))} over` : `${fmtDuration(sla.dueInMins ?? 0)} left`}
    </span>
  );
}

export default function Cases() {
  const nav = useNavigate();
  const [sort, setSort] = useState("priority");
  const [category, setCategory] = useState("all");
  const [band, setBand] = useState("all");
  const [channel, setChannel] = useState("all");
  const [outcome, setOutcome] = useState("all");
  const [q, setQ] = useState("");
  const [view, setView] = useState<View>("all");

  const v = (x: string) => (x === "all" ? undefined : x);
  const { data, isLoading } = useCases({ sort, category: v(category), band: v(band), channel: v(channel), outcome: v(outcome), limit: 200 });

  const rows = useMemo(() => {
    let list = data ?? [];
    if (view === "attention") list = list.filter((c) => c.priority_band === "CRITICAL" || c.priority_band === "HIGH");
    else if (view === "unresolved") list = list.filter((c) => OPEN.has(c.outcome ?? ""));
    else if (view === "complaints") list = list.filter((c) => c.category === "COMPLAINT");
    if (q.trim()) {
      const needle = q.toLowerCase();
      list = list.filter((c) =>
        [c.author_name, c.author_handle, c.content, c.insurer, c.product].filter(Boolean).some((f) => f!.toLowerCase().includes(needle)),
      );
    }
    return list;
  }, [data, view, q]);

  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3 }} className="space-y-5">
      <PageHeader title="Cases" subtitle={`${rows.length} ${rows.length === 1 ? "case" : "cases"} in view`} />

      <div className="flex flex-wrap items-center gap-2">
        {VIEWS.map((vw) => (
          <Button key={vw.id} size="sm" variant={view === vw.id ? "default" : "outline"} className="h-8" onClick={() => setView(vw.id)}>
            {vw.label}
          </Button>
        ))}
        <div className="relative ml-auto">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search author, content, insurer…"
            className="h-8 w-56 rounded-lg border border-border bg-background pl-8 pr-3 text-xs outline-none ring-ring placeholder:text-muted-foreground focus-visible:ring-2"
          />
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <Facet label="Sort" value={sort} onChange={setSort} options={["priority", "created"]} />
        <Facet label="Category" value={category} onChange={setCategory} options={CATS} />
        <Facet label="Band" value={band} onChange={setBand} options={BANDS} />
        <Facet label="Channel" value={channel} onChange={setChannel} options={CHANNELS} />
        <Facet label="Outcome" value={outcome} onChange={setOutcome} options={OUTCOMES} />
      </div>

      <div className="glass-card overflow-hidden rounded-xl">
        <div className="overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow className="bg-muted/40 hover:bg-muted/40">
                <TableHead className="w-[150px]">Priority</TableHead>
                <TableHead>Author</TableHead>
                <TableHead>Category</TableHead>
                <TableHead className="min-w-[240px]">Summary</TableHead>
                <TableHead>Insurer / Product</TableHead>
                <TableHead>SLA</TableHead>
                <TableHead>Identity</TableHead>
                <TableHead>Outcome</TableHead>
                <TableHead className="text-right">Created</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((c) => (
                <TableRow key={c.id} className="cursor-pointer" onClick={() => nav(`/cases/${c.id}`)}>
                  <TableCell><PriorityMeter score={c.priority_score} /></TableCell>
                  <TableCell>
                    <div className="font-medium">{c.author_name || c.author_handle}</div>
                    <div className="mt-1"><ChannelBadge ch={c.channel} /></div>
                  </TableCell>
                  <TableCell><CategoryBadge c={c.category} /></TableCell>
                  <TableCell className="max-w-[320px]"><div className="line-clamp-2 text-muted-foreground">{c.content}</div></TableCell>
                  <TableCell>
                    <div className="text-xs">{c.insurer || "—"}</div>
                    <div className="text-[11px] text-muted-foreground">{c.product || ""}</div>
                  </TableCell>
                  <TableCell><SlaCell c={c} /></TableCell>
                  <TableCell>
                    {c.identified == null ? <span className="text-muted-foreground">—</span> : c.identified ? <span className="text-good">identified</span> : <span className="text-warn">unresolved</span>}
                    {c.has_rca && <span className="ml-1 text-primary">· RCA</span>}
                  </TableCell>
                  <TableCell><OutcomeBadge o={c.outcome} /></TableCell>
                  <TableCell className="whitespace-nowrap text-right text-xs text-muted-foreground">{fmtRelative(c.created_at)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
        {isLoading && <div className="p-4"><LoadingRows rows={6} /></div>}
        {!isLoading && !rows.length && <EmptyState icon={<Inbox className="h-5 w-5" />}>No cases match these filters.</EmptyState>}
      </div>
    </motion.div>
  );
}
