import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import {
  AlertTriangle, Cable, CheckCircle2, ExternalLink, Inbox, Loader2,
  MessageSquareReply, Radio, RefreshCw, Search, Send,
} from "lucide-react";
import { toast } from "sonner";
import { useQueryClient } from "@tanstack/react-query";
import { useConnectors, useLookup, useReply, useScrapeRun, useStartScrape } from "@/api/client";
import { PageHeader, SectionCard, EmptyState } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { CategoryBadge, ChannelBadge, Chip, OutcomeBadge } from "@/components/badges";

const inputCls =
  "h-9 w-full rounded-lg border border-border bg-background px-3 text-sm outline-none ring-ring placeholder:text-muted-foreground focus-visible:ring-2";
const errMsg = (e: unknown) => (e instanceof Error ? e.message : String(e));

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block space-y-1.5">
      <span className="text-xs font-medium text-muted-foreground">{label}</span>
      {children}
    </label>
  );
}

function PlatformSelect({ value, onChange, withAuto = false }: { value: string; onChange: (v: string) => void; withAuto?: boolean }) {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger className="h-9 text-sm"><SelectValue /></SelectTrigger>
      <SelectContent>
        {withAuto && <SelectItem value="auto">Auto-detect</SelectItem>}
        <SelectItem value="linkedin">LinkedIn</SelectItem>
        <SelectItem value="twitter">Twitter / X</SelectItem>
      </SelectContent>
    </Select>
  );
}

// ── Services status strip ────────────────────────────────────────────────────
function StatusStrip() {
  const { data, refetch, isFetching } = useConnectors();
  return (
    <SectionCard
      title="Connector services"
      description="Reachability of the scrape, metrics & reply services"
      tone="info"
      icon={<Cable className="h-4 w-4" />}
      action={
        <Button size="sm" variant="outline" className="h-8" onClick={() => refetch()}>
          <RefreshCw className={isFetching ? "h-3.5 w-3.5 animate-spin" : "h-3.5 w-3.5"} /> Refresh
        </Button>
      }
      contentClassName="p-0"
    >
      <div className="grid grid-cols-1 divide-y divide-border/60 sm:grid-cols-3 sm:divide-x sm:divide-y-0">
        {(data ?? []).map((s) => (
          <div key={s.name} className="flex items-center justify-between gap-2 px-5 py-3.5">
            <div className="min-w-0">
              <div className="text-sm font-semibold capitalize">{s.name}</div>
              <div className="truncate text-[11px] text-muted-foreground">{s.url}</div>
            </div>
            <Chip tone={s.reachable ? "good" : "bad"}>{s.reachable ? "online" : s.detail || "offline"}</Chip>
          </div>
        ))}
        {!data && <div className="px-5 py-3.5 text-sm text-muted-foreground">Checking services…</div>}
      </div>
    </SectionCard>
  );
}

// ── Scrape & ingest ──────────────────────────────────────────────────────────
function ScrapePanel() {
  const qc = useQueryClient();
  const start = useStartScrape();
  const [runId, setRunId] = useState<string>();
  const run = useScrapeRun(runId);
  const status = run.data?.status;

  const [source, setSource] = useState("linkedin");
  const [terms, setTerms] = useState("");
  const [maxAge, setMaxAge] = useState("");
  const [store, setStore] = useState(true);

  // Fire once when a run completes: refresh the case-derived views + toast.
  useEffect(() => {
    if (status === "done") {
      qc.invalidateQueries({ queryKey: ["cases"] });
      qc.invalidateQueries({ queryKey: ["summary"] });
      qc.invalidateQueries({ queryKey: ["timeseries"] });
      toast.success("Scrape complete", { description: `${run.data?.ingested ?? 0} of ${run.data?.collected ?? 0} posts ingested` });
    } else if (status === "error") {
      toast.error("Scrape failed", { description: run.data?.error ?? "see connector logs" });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status]);

  const running = start.isPending || status === "running";

  function runScrape() {
    const body = {
      source,
      terms: terms.trim() ? terms.split(",").map((t) => t.trim()).filter(Boolean) : undefined,
      max_age_minutes: maxAge.trim() ? Number(maxAge) : undefined,
      store,
    };
    start.mutate(body, {
      onSuccess: (r) => {
        setRunId(r.run_id);
        toast.success("Scrape started", { description: `${source} · running in the background` });
      },
      onError: (e) => toast.error("Could not start scrape", { description: errMsg(e) }),
    });
  }

  const outcomes = run.data?.outcomes ?? [];

  return (
    <SectionCard
      title="Scrape & ingest"
      description="Pull fresh posts and run each through the triage graph"
      tone="brand"
      icon={<Radio className="h-4 w-4" />}
    >
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
        <Field label="Source">
          <PlatformSelect value={source} onChange={setSource} />
        </Field>
        <div className="sm:col-span-2">
          <Field label="Search terms (comma-separated, optional)">
            <input className={inputCls} value={terms} onChange={(e) => setTerms(e.target.value)} placeholder="policybazaar claim, pb health" />
          </Field>
        </div>
        <Field label="Max age (min)">
          <input className={inputCls} value={maxAge} onChange={(e) => setMaxAge(e.target.value)} placeholder="180" inputMode="numeric" />
        </Field>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-2 text-sm text-muted-foreground">
          <input type="checkbox" checked={store} onChange={(e) => setStore(e.target.checked)} className="h-4 w-4 rounded border-border" />
          Also store in the connector's own DB
        </label>
        <Button className="ml-auto" disabled={running} onClick={runScrape}>
          {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Radio className="h-4 w-4" />}
          {running ? "Scraping…" : "Run scrape"}
        </Button>
      </div>

      {run.data && (
        <div className="mt-4 space-y-3 border-t border-border/60 pt-4">
          <div className="flex flex-wrap items-center gap-3 text-sm">
            {status === "running" && <span className="inline-flex items-center gap-1.5 text-info"><Loader2 className="h-4 w-4 animate-spin" /> Scraping &amp; ingesting…</span>}
            {status === "done" && <span className="inline-flex items-center gap-1.5 text-good"><CheckCircle2 className="h-4 w-4" /> Done</span>}
            {status === "error" && <span className="inline-flex items-center gap-1.5 text-bad"><AlertTriangle className="h-4 w-4" /> {run.data.error ?? "Failed"}</span>}
            <span className="text-muted-foreground">collected <b className="text-foreground">{run.data.collected}</b></span>
            <span className="text-muted-foreground">ingested <b className="text-foreground">{run.data.ingested}</b></span>
          </div>

          {outcomes.length > 0 && (
            <div className="overflow-hidden rounded-lg border border-border/60">
              <Table>
                <TableHeader>
                  <TableRow className="bg-muted/40 hover:bg-muted/40">
                    <TableHead>Author</TableHead>
                    <TableHead>Channel</TableHead>
                    <TableHead>Category</TableHead>
                    <TableHead>Outcome</TableHead>
                    <TableHead className="text-right">Case</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {outcomes.map((o, i) => (
                    <TableRow key={o.entry_id ?? i} className="hover:bg-muted/30">
                      <TableCell className="max-w-[220px]"><div className="truncate font-medium">{o.author || "—"}</div></TableCell>
                      <TableCell><ChannelBadge ch={o.channel} /></TableCell>
                      <TableCell>{o.error ? <Chip tone="bad">error</Chip> : <CategoryBadge c={o.category} />}</TableCell>
                      <TableCell>
                        {o.error ? <span className="text-xs text-bad" title={o.error}>{o.error.slice(0, 48)}</span>
                          : <span className="inline-flex items-center gap-1"><OutcomeBadge o={o.outcome} />{o.duplicate && <span className="text-[11px] text-muted-foreground">dup</span>}</span>}
                      </TableCell>
                      <TableCell className="text-right">
                        {o.entry_id ? (
                          <Link to={`/cases/${o.entry_id}`} className="inline-flex items-center gap-1 text-xs text-primary hover:underline">
                            open <ExternalLink className="h-3 w-3" />
                          </Link>
                        ) : <span className="text-xs text-muted-foreground">—</span>}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
          {status === "done" && !outcomes.length && <EmptyState icon={<Inbox className="h-5 w-5" />}>No posts matched — nothing ingested.</EmptyState>}
        </div>
      )}
    </SectionCard>
  );
}

// ── Post lookup (engagement) ─────────────────────────────────────────────────
function LookupPanel() {
  const lookup = useLookup();
  const [url, setUrl] = useState("");
  const [platform, setPlatform] = useState("auto");

  function run() {
    if (!url.trim()) return;
    lookup.mutate(
      { post_url: url.trim(), platform: platform === "auto" ? undefined : platform },
      { onError: (e) => toast.error("Lookup failed", { description: errMsg(e) }) },
    );
  }

  const r = lookup.data;
  return (
    <SectionCard title="Post lookup" description="Current like &amp; comment counts for one post" tone="info" icon={<Search className="h-4 w-4" />}>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-[1fr_160px]">
        <Field label="Post URL">
          <input className={inputCls} value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://www.linkedin.com/feed/update/…" />
        </Field>
        <Field label="Platform"><PlatformSelect value={platform} onChange={setPlatform} withAuto /></Field>
      </div>
      <div className="mt-3 flex items-center gap-3">
        <Button variant="secondary" disabled={lookup.isPending || !url.trim()} onClick={run}>
          {lookup.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />} Look up
        </Button>
        {r && (
          <div className="flex items-center gap-2 text-sm">
            <Chip tone="info">{r.likes ?? 0} likes</Chip>
            <Chip tone="brand">{r.comments ?? 0} comments</Chip>
            {r.platform && <span className="text-xs capitalize text-muted-foreground">{r.platform}</span>}
          </div>
        )}
      </div>
    </SectionCard>
  );
}

// ── Reply on channel ─────────────────────────────────────────────────────────
function ReplyPanel() {
  const reply = useReply();
  const [url, setUrl] = useState("");
  const [message, setMessage] = useState("");
  const [platform, setPlatform] = useState("auto");
  const [confirm, setConfirm] = useState(false);

  function send() {
    if (!url.trim() || !message.trim() || !confirm) return;
    reply.mutate(
      { post_url: url.trim(), message: message.trim(), platform: platform === "auto" ? undefined : platform },
      {
        onSuccess: (res) => {
          toast.success("Reply published", { description: res.status });
          setMessage("");
          setConfirm(false);
        },
        onError: (e) => toast.error("Reply failed", { description: errMsg(e) }),
      },
    );
  }

  return (
    <SectionCard title="Reply on channel" description="Publish a reply on the post's native platform" tone="good" icon={<MessageSquareReply className="h-4 w-4" />}>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-[1fr_160px]">
        <Field label="Post URL">
          <input className={inputCls} value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://x.com/user/status/…" />
        </Field>
        <Field label="Platform"><PlatformSelect value={platform} onChange={setPlatform} withAuto /></Field>
      </div>
      <div className="mt-3">
        <Field label="Message">
          <textarea
            className={inputCls.replace("h-9", "min-h-[80px] py-2")}
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder="Thanks for flagging this — we've escalated it and will follow up shortly."
          />
        </Field>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-2 text-sm text-warn">
          <input type="checkbox" checked={confirm} onChange={(e) => setConfirm(e.target.checked)} className="h-4 w-4 rounded border-border" />
          I understand this posts a public reply
        </label>
        <Button className="ml-auto" disabled={reply.isPending || !confirm || !url.trim() || !message.trim()} onClick={send}>
          {reply.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />} Send reply
        </Button>
      </div>
    </SectionCard>
  );
}

export default function Connectors() {
  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3 }} className="space-y-5">
      <PageHeader title="Connectors" subtitle="Scrape social sources into the pipeline, look up engagement, and reply on-channel" />
      <StatusStrip />
      <ScrapePanel />
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <LookupPanel />
        <ReplyPanel />
      </div>
    </motion.div>
  );
}
