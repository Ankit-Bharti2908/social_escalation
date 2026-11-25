// Deterministic *sample* data for dashboard sections the backend doesn't serve yet
// (SLA, sentiment trend, geo, agent latency, CSAT, engagement history).
// Everywhere this is consumed, the UI shows a <DataBadge/> ("sample"). Swap these
// functions for real endpoints later without touching the components.

function hashSeed(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}
function mulberry32(a: number) {
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
/** seeded PRNG — same seed always yields the same stream (stable across renders). */
function rng(seed: string) {
  return mulberry32(hashSeed(seed));
}

export function lastNDays(n: number): string[] {
  const out: string[] = [];
  const today = new Date();
  for (let i = n - 1; i >= 0; i--) {
    const d = new Date(today);
    d.setDate(today.getDate() - i);
    out.push(d.toISOString().slice(0, 10));
  }
  return out;
}

// ── per-case SLA (mock) ──────────────────────────────────────────────────── #
const SLA_TARGET: Record<string, number> = { CRITICAL: 60, HIGH: 240, MEDIUM: 480, LOW: 1440 };
const OPEN = new Set(["needs_human", "info_requested", "pending"]);

export type MockSla = {
  targetMins: number;
  firstResponseMins: number;
  resolutionMins: number | null;
  open: boolean;
  breached: boolean;
  dueInMins: number | null; // negative => overdue
};

export function caseSla(row: {
  id: string;
  priority_band?: string | null;
  created_at: string;
  outcome?: string | null;
}): MockSla {
  const r = rng(row.id + "|sla");
  const target = SLA_TARGET[row.priority_band ?? "MEDIUM"] ?? 480;
  const frt = Math.round(target * (0.25 + r() * 1.3));
  const open = OPEN.has(row.outcome ?? "");
  const ageMins = Math.max(0, (Date.now() - new Date(row.created_at).getTime()) / 60000);
  const resolutionMins = open ? null : Math.round(target * (0.4 + r() * 1.8));
  const dueInMins = open ? Math.round(target - ageMins) : null;
  const breached = open ? (dueInMins ?? 0) < 0 : frt > target;
  return { targetMins: target, firstResponseMins: frt, resolutionMins, open, breached, dueInMins };
}

// ── KPI tiles (mock) ─────────────────────────────────────────────────────── #
export type MockKpi = { value: number; delta: number; spark: number[] };
function kpi(seed: string, base: number, spread: number, deltaRange = 28): MockKpi {
  const r = rng(seed);
  const spark = Array.from({ length: 14 }, () => Math.max(0, Math.round(base + (r() - 0.5) * spread)));
  return { value: spark[spark.length - 1], delta: Math.round((r() - 0.5) * deltaRange), spark };
}

export function mockKpis() {
  const sla = kpi("sla", 88, 10);
  return {
    frtMins: kpi("frt", 42, 26),
    resolutionHours: kpi("res", 9, 5),
    slaCompliance: { ...sla, value: Math.min(99, sla.value) },
    csat: kpi("csat", 86, 9),
  };
}

// ── sentiment (mock aggregate; per-case sentiment IS real from LinkedIn metadata) ── #
export function sentimentTrend(days = 30) {
  return lastNDays(days).map((day) => {
    const r = rng(day + "|sent");
    return {
      day: day.slice(5),
      positive: Math.round(4 + r() * 10),
      neutral: Math.round(2 + r() * 6),
      negative: Math.round(1 + r() * 7),
    };
  });
}
export function sentimentBreakdown() {
  return sentimentTrend(30).reduce(
    (a, d) => ({ positive: a.positive + d.positive, neutral: a.neutral + d.neutral, negative: a.negative + d.negative }),
    { positive: 0, neutral: 0, negative: 0 },
  );
}

// ── geography (mock) ─────────────────────────────────────────────────────── #
export function geoDistribution() {
  const regions = [
    "Maharashtra", "Delhi NCR", "Karnataka", "Tamil Nadu", "Gujarat",
    "Uttar Pradesh", "West Bengal", "Telangana", "Rajasthan", "Kerala",
  ];
  return regions
    .map((region) => ({ region, value: Math.round(6 + rng(region + "|geo")() * 70) }))
    .sort((a, b) => b.value - a.value);
}

// ── top platform / channel breakdown (mock) ─────────────────────────────── #
// The live pipeline only ingests email / LinkedIn / X; this sample list mirrors the broader
// social-listening surface (Facebook, Instagram, …) shown in the leadership view. Badge as sample.
export function topPlatforms(): { platform: string; count: number }[] {
  return [
    { platform: "Facebook", count: 8987 },
    { platform: "Instagram", count: 5036 },
    { platform: "LinkedIn", count: 3931 },
    { platform: "Twitter", count: 1138 },
    { platform: "Mobile App", count: 488 },
    { platform: "Topic", count: 419 },
    { platform: "Youtube", count: 314 },
    { platform: "Google Business", count: 111 },
    { platform: "iOS App", count: 44 },
    { platform: "Trustpilot", count: 8 },
  ].sort((a, b) => b.count - a.count);
}

// ── agent / node latency (mock) ──────────────────────────────────────────── #
export function nodeLatency() {
  const nodes = ["dedup", "classify", "extract", "resolve", "rca", "respond"];
  return nodes.map((node) => {
    const f = rng(node + "|lat");
    const p50 = Math.round(110 + f() * 850);
    return { node, p50, p95: Math.round(p50 * (1.5 + f())) };
  });
}

// ── agent confidence distribution (mock) ─────────────────────────────────── #
export function confidenceHistogram(seed: string) {
  const labels = ["<50%", "50–70%", "70–85%", "85–95%", "95–100%"];
  const f = rng(seed + "|conf");
  return labels.map((bucket, i) => ({ bucket, count: Math.round((i + 1) * (3 + f() * 9)) }));
}

// ── engagement-over-time for a single case (mock) ────────────────────────── #
export function engagementHistory(seed: string, points = 12): number[] {
  const f = rng(seed + "|eng");
  let v = 20 + f() * 50;
  return Array.from({ length: points }, () => {
    v = Math.max(0, v + (f() - 0.32) * 40);
    return Math.round(v);
  });
}
