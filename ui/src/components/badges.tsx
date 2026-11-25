import { cva, type VariantProps } from "class-variance-authority";
import { FlaskConical, Linkedin, Mail, Twitter } from "lucide-react";
import { cn } from "@/lib/utils";
import type { Category, Channel, Outcome } from "@/types";

export type Tone = "brand" | "info" | "good" | "warn" | "bad" | "muted";

/** data-viz color per tone — used by charts/meters (theme-aware via CSS vars). */
export const TONE_VAR: Record<Tone, string> = {
  brand: "hsl(var(--brand))",
  info: "hsl(var(--info))",
  good: "hsl(var(--good))",
  warn: "hsl(var(--warn))",
  bad: "hsl(var(--bad))",
  muted: "hsl(var(--muted-foreground))",
};

/** solid fill class per tone — for meters/bars. */
export const TONE_FILL: Record<Tone, string> = {
  brand: "bg-brand",
  info: "bg-info",
  good: "bg-good",
  warn: "bg-warn",
  bad: "bg-bad",
  muted: "bg-muted-foreground",
};

/** text color class per tone — headings / values (muted falls back to readable foreground). */
export const TONE_TEXT: Record<Tone, string> = {
  brand: "text-brand", info: "text-info", good: "text-good", warn: "text-warn", bad: "text-bad", muted: "text-foreground",
};

/** soft translucent tint per tone — icon chips / accents. */
export const TONE_SOFT_BG: Record<Tone, string> = {
  brand: "bg-brand/10", info: "bg-info/10", good: "bg-good/10", warn: "bg-warn/10", bad: "bg-bad/10", muted: "bg-muted",
};

const chipVariants = cva(
  "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium leading-tight whitespace-nowrap",
  {
    variants: {
      tone: {
        brand: "border-brand/30 bg-brand/10 text-brand",
        info: "border-info/30 bg-info/10 text-info",
        good: "border-good/30 bg-good/10 text-good",
        warn: "border-warn/30 bg-warn/10 text-warn",
        bad: "border-bad/30 bg-bad/10 text-bad",
        muted: "border-border bg-muted text-muted-foreground",
      },
    },
    defaultVariants: { tone: "muted" },
  },
);

export function Chip({
  tone,
  className,
  children,
}: VariantProps<typeof chipVariants> & { className?: string; children: React.ReactNode }) {
  return <span className={cn(chipVariants({ tone }), className)}>{children}</span>;
}

// ── tone maps (also consumed by charts) ───────────────────────────────────── #
const CAT_TONE: Record<string, Tone> = {
  COMPLAINT: "bad", APPRECIATION: "good", QUERY: "info", FEEDBACK: "info", LEAD: "brand",
  NEWS: "muted", SPAM: "muted", OTHER: "muted",
};
export const catTone = (c?: string | null): Tone => (c ? CAT_TONE[c] ?? "muted" : "muted");

const OUTCOME_TONE: Record<string, Tone> = {
  replied: "good", rca_complete: "brand", resolved: "brand",
  needs_human: "warn", info_requested: "warn", dropped: "muted", duplicate: "muted", pending: "muted",
};
const OUTCOME_LABEL: Record<string, string> = {
  replied: "replied", rca_complete: "RCA done", resolved: "resolved", needs_human: "needs human",
  info_requested: "info requested", dropped: "dropped", duplicate: "duplicate", pending: "pending",
};
export const outcomeTone = (o?: string | null): Tone => (o ? OUTCOME_TONE[o] ?? "muted" : "muted");

const BAND_TONE: Record<string, Tone> = { CRITICAL: "bad", HIGH: "warn", MEDIUM: "info", LOW: "muted" };
export const bandTone = (b?: string | null): Tone => (b ? BAND_TONE[b] ?? "muted" : "muted");

const SENT_TONE: Record<string, Tone> = { positive: "good", negative: "bad", neutral: "muted", mixed: "warn" };
export const sentTone = (s?: string | null): Tone => (s ? SENT_TONE[s.toLowerCase()] ?? "muted" : "muted");

// ── domain badges ──────────────────────────────────────────────────────────　#
export function CategoryBadge({ c }: { c?: Category | null }) {
  return <Chip tone={catTone(c)}>{c ? c.toLowerCase() : "unclassified"}</Chip>;
}

export function OutcomeBadge({ o }: { o?: Outcome | null }) {
  return <Chip tone={outcomeTone(o)}>{o ? OUTCOME_LABEL[o] ?? o : "—"}</Chip>;
}

export function PriorityBadge({ band, score }: { band?: string | null; score?: number | null }) {
  if (!band) return <Chip tone="muted">—</Chip>;
  return (
    <Chip tone={bandTone(band)}>
      {band}
      {score != null && <span className="num opacity-70">· {score}</span>}
    </Chip>
  );
}

export function SentimentBadge({ s }: { s?: string | null }) {
  if (!s) return null;
  return <Chip tone={sentTone(s)}>{s.toLowerCase()}</Chip>;
}

const CHANNEL_META: Record<string, { label: string; Icon: typeof Mail }> = {
  email: { label: "Email", Icon: Mail },
  linkedin: { label: "LinkedIn", Icon: Linkedin },
  x: { label: "X", Icon: Twitter },
};
export function ChannelBadge({ ch, withLabel = true }: { ch?: Channel | string | null; withLabel?: boolean }) {
  const meta = ch ? CHANNEL_META[ch] : undefined;
  const Icon = meta?.Icon ?? Mail;
  return (
    <span className="inline-flex items-center gap-1 rounded-md border border-border bg-muted px-1.5 py-0.5 text-[11px] font-medium text-muted-foreground">
      <Icon className="h-3 w-3" />
      {withLabel && (meta?.label ?? ch ?? "—")}
    </span>
  );
}

/** marks sections backed by mock/sample data. */
export function DataBadge({ className }: { className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full border border-warn/30 bg-warn/10 px-2 py-0.5 text-[10px] font-medium uppercase tracking-wide text-warn",
        className,
      )}
      title="Illustrative sample data — not yet served by the backend"
    >
      <FlaskConical className="h-2.5 w-2.5" />
      sample
    </span>
  );
}
