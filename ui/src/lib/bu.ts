// Keyword-inferred Business Unit + issue tagging for complaint text.
// Ported from the PB Social Pulse prototype (docs/pb-leadership-pulse-v3.tsx) — the source
// export has no BU / issue-tag column, so both are inferred from the message text. Treat the
// output as directional, not exact. Used by the home "Escalations by BU" / "Recurring issues"
// panels, which run this client-side over real COMPLAINT cases.

export interface IssueRule {
  sub: string;
  kw: string[];
}

// Two-level, BU-aware issue taxonomy: each BU has its own issue vocabulary.
// Order matters within a BU's rule set — first keyword match wins; the empty-kw rule is the fallback.
export const BU_ISSUE_RULES: Record<string, IssueRule[]> = {
  Health: [
    { sub: "Annual health checkup related", kw: ["annual health checkup", "health checkup", "free checkup", "preventive checkup"] },
    { sub: "Cashless claim denied", kw: ["cashless", "tpa", "pre-auth", "preauth"] },
    { sub: "Claim reimbursement pending", kw: ["claim pending", "reimbursement", "claim amount", "claim not", "claim status", "claim no", "claim number"] },
    { sub: "Major treatment / surgery claim", kw: ["cancer", "surgery", "operated", "operation", "knee replacement", "hip replacement", "icu", "chemo", "dialysis", "admitted in hospital", "discharge summary", "surgical"] },
    { sub: "Refund related", kw: ["refund", "money back", "amount deducted"] },
    { sub: "Policy document / copy", kw: ["policy copy", "policy document", "send my policy"] },
    { sub: "Renewal / premium issue", kw: ["renewal", "premium hike", "premium increased"] },
    { sub: "Mis-selling complaint", kw: ["mis-sold", "mis sold", "never asked for", "without consent", "agent promised"] },
    { sub: "General service issue", kw: [] },
  ],
  Motor: [
    { sub: "Claim pending / surveyor delay", kw: ["surveyor", "claim pending", "accident", "car claim"] },
    { sub: "Endorsement not processed", kw: ["endorsement"] },
    { sub: "Refund related", kw: ["refund", "money back"] },
    { sub: "Renewal / premium issue", kw: ["renewal", "premium hike", "premium increased"] },
    { sub: "Mis-selling complaint", kw: ["mis-sold", "mis sold", "without consent"] },
    { sub: "General service issue", kw: [] },
  ],
  "Two Wheeler": [
    { sub: "Claim pending / surveyor delay", kw: ["surveyor", "claim pending", "accident", "bike claim"] },
    { sub: "Endorsement not processed", kw: ["endorsement"] },
    { sub: "Refund related", kw: ["refund", "money back"] },
    { sub: "Renewal / premium issue", kw: ["renewal", "premium hike"] },
    { sub: "General service issue", kw: [] },
  ],
  "Term Life": [
    { sub: "Death claim pending", kw: ["death claim", "nominee claim"] },
    { sub: "Mis-selling complaint", kw: ["mis-sold", "mis sold", "never asked for", "without consent"] },
    { sub: "Policy document / copy", kw: ["policy copy", "policy document"] },
    { sub: "Refund related", kw: ["refund", "free look", "cancel my policy"] },
    { sub: "Renewal / premium issue", kw: ["renewal", "premium hike"] },
    { sub: "General service issue", kw: [] },
  ],
  Investments: [
    { sub: "KYC verification pending", kw: ["kyc"] },
    { sub: "Redemption / withdrawal delay", kw: ["redemption", "withdrawal"] },
    { sub: "NAV / statement dispute", kw: ["nav", "statement"] },
    { sub: "Unsubscribe / opt-out", kw: ["unsubscribe", "stop calling", "stop messaging", "remove my number"] },
    { sub: "General service issue", kw: [] },
  ],
  Travel: [
    { sub: "Claim pending", kw: ["claim pending", "trip cancel", "baggage"] },
    { sub: "Refund related", kw: ["refund"] },
    { sub: "Policy document / copy", kw: ["policy copy"] },
    { sub: "General service issue", kw: [] },
  ],
  Unclassified: [
    { sub: "Unsubscribe / opt-out", kw: ["unsubscribe", "stop calling", "stop messaging", "remove my number", "do not call"] },
    { sub: "General complaint", kw: [] },
  ],
};

export function inferBUIssue(bu: string, msg: string | null | undefined): string {
  const m = (msg || "").toLowerCase();
  const rules = BU_ISSUE_RULES[bu] ?? BU_ISSUE_RULES.Unclassified;
  for (const r of rules) {
    if (r.kw.length === 0) continue; // skip fallback on the first pass
    if (r.kw.some((k) => m.includes(k))) return r.sub;
  }
  const fallback = rules.find((r) => r.kw.length === 0);
  return fallback ? fallback.sub : "General service issue";
}

export interface BuRule {
  bu: string;
  kw: string[];
}

export const BU_RULES: BuRule[] = [
  {
    bu: "Health",
    kw: [
      "health insurance", "health policy", "cashless", "hospital", "tpa", "pre-auth", "preauth", "wellness", "mediclaim",
      "star health", "hdfc ergo", "care health", "niva bupa", "aditya birla health", "manipal cigna", "max bupa", "religare health",
      "cancer", "surgery", "operated", "operation", "knee replacement", "hip replacement", "icu", "treatment cost", "discharge summary",
      "medical bill", "surgical", "chemo", "dialysis", "diagnosis", "admitted in hospital", "health checkup", "checkup",
    ],
  },
  {
    bu: "Motor",
    kw: [
      "motor", "car insurance", "surveyor", "vehicle insurance", "vehicle damage", "car damage", "car repair", "third party",
      "bajaj allianz", "icici lombard", "tata aig", "future generali", "national insurance", "united india",
      "accident", "dent", "scratch", "windshield", "garage", "cashless garage", "own damage",
    ],
  },
  {
    bu: "Two Wheeler",
    kw: ["two wheeler", "bike insurance", "bike policy", "scooter", "bike claim", "scooter claim", "bike damage"],
  },
  {
    bu: "Term Life",
    kw: [
      "term insurance", "term plan", "life insurance", "sum assured", "nominee", "death claim",
      "max life", "hdfc life", "icici prudential", "tata aia", "lic", "pnb metlife", "bajaj allianz life",
    ],
  },
  {
    bu: "Investments",
    kw: ["investment", "mutual fund", "nav", "kyc", "redemption", "withdrawal", "sip", "elss", "ulip", "portfolio"],
  },
  {
    bu: "Travel",
    kw: ["travel insurance", "trip", "flight delay", "baggage", "trip cancellation", "visa insurance"],
  },
];

export function inferBU(msg: string | null | undefined): string {
  if (!msg) return "Unclassified";
  const m = msg.toLowerCase();
  for (const r of BU_RULES) if (r.kw.some((k) => m.includes(k))) return r.bu;
  return "Unclassified";
}

/** Fallback to the extracted product's BU when the message text alone yields "Unclassified". */
export function buFromProduct(product: string | null | undefined): string | null {
  const p = (product || "").toLowerCase();
  if (p === "health") return "Health";
  if (p === "motor") return "Motor";
  if (p === "twowheeler" || p === "two wheeler") return "Two Wheeler";
  return null;
}

/** A case's owning BU: keyword inference over its text, falling back to the extracted product. */
export function resolveBU(content: string | null | undefined, product?: string | null): string {
  const bu = inferBU(content);
  return bu === "Unclassified" ? buFromProduct(product) ?? "Unclassified" : bu;
}

export const RISK_KW = ["irdai", "irda", "consumer court", "fraud", "robbery", "legal action", "senior citizen", "admitted", "police"];

export function riskFlags(msg: string | null | undefined): string[] {
  const m = (msg || "").toLowerCase();
  return RISK_KW.filter((k) => m.includes(k));
}
