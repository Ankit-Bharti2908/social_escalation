// Mirrors app/schemas.py

export type Channel = "email" | "linkedin" | "x";
export type Category =
  | "SPAM" | "COMPLAINT" | "APPRECIATION" | "NEWS" | "QUERY" | "FEEDBACK" | "LEAD" | "OTHER";
export type Product = "Health" | "Motor" | "TwoWheeler" | "Other";
export type Outcome =
  | "duplicate" | "dropped" | "replied" | "resolved" | "rca_complete"
  | "info_requested" | "needs_human" | "pending";

export interface Entry {
  id: string;
  channel: Channel;
  author_handle: string;
  author_name?: string | null;
  subject?: string | null;
  content: string;
  url?: string | null;
  external_id?: string | null;
  metadata: Record<string, any>;
  received_at: string;
  created_at: string;
}

export interface Classification {
  id: string; entry_id: string; classification: Category;
  confidence: number; reason: string; model: string; created_at: string;
}

export interface Reply {
  id: string; entry_id: string; message: string;
  category?: Category | null; model: string; created_at: string;
  posted?: boolean; post_status?: string | null; posted_at?: string | null;
}

export interface Extraction {
  id: string; entry_id: string;
  insured_name?: string | null; insurer_name?: string | null; product: Product;
  policy_no?: string | null; plan_name?: string | null;
  vehicle_registration_number?: string | null; model: string; created_at: string;
}

export interface IdentityCandidate {
  customer_id?: string | null; lead_id?: string | null; insured_name?: string | null;
  product?: string | null; insurer?: string | null; plan_name?: string | null;
  policy_no?: string | null; registration_number?: string | null;
  score: number; matched_on: string[];
}

export interface IdentityResolution {
  id: string; entry_id: string; identified: boolean; confidence: number;
  candidate_count: number; candidates: IdentityCandidate[]; created_at: string;
}

export interface RcaEvidence { ref: string; source: string; cited_as: string; detail: string; }
export interface RcaEvent { date?: string | null; description: string; source_refs: string[]; evidence?: RcaEvidence[]; }
export interface RcaGap { category: string; title: string; detail: string; source_refs: string[]; evidence?: RcaEvidence[]; }
export interface RcaActionItems { product: string[]; process: string[]; bd_team: string[]; communications: string[]; }
export interface RcaResult {
  issue_type?: string | null; sub_issue_type?: string | null; insurer?: string | null;
  case_summary: string; events: RcaEvent[]; identified_gaps: RcaGap[];
  action_items: RcaActionItems; current_standing: string; root_cause: string;
  confidence: number; sources_used: string[];
}
export interface RcaAnalysis {
  id: string; entry_id?: string | null; lead_id: string; result: RcaResult;
  model: string; created_at: string;
}

export interface TraceEvent { node: string; status: string; summary: string; data: Record<string, any>; }
export interface RunTrace { run_id: string; entry_id: string; outcome: Outcome; started_at: string; events: TraceEvent[]; }

export interface CaseRow {
  id: string; channel: Channel; author_handle: string; author_name?: string | null;
  content: string; created_at: string;
  category?: Category | null; outcome?: Outcome | null;
  priority_score?: number | null; priority_band?: string | null;
  insurer?: string | null; product?: string | null;
  identified?: boolean | null; has_rca: boolean;
}

export interface CaseDetail {
  entry: Entry; priority_score?: number | null; priority_band?: string | null;
  classification?: Classification | null; reply?: Reply | null; extraction?: Extraction | null;
  resolution?: IdentityResolution | null; rca?: RcaAnalysis | null; trace?: RunTrace | null;
}

export interface AnalyticsSummary {
  total: number;
  by_category: Record<string, number>; by_outcome: Record<string, number>;
  by_channel: Record<string, number>; by_band: Record<string, number>;
  by_product: Record<string, number>; by_insurer: Record<string, number>;
  reply_rate: number; identified_rate: number; rca_count: number; critical: number;
}

export interface TimeseriesPoint { day: string; total: number; by_category: Record<string, number>; }

// ── Source connector (scrape / lookup / reply) ──────────────────────────────
export interface ConnectorService { name: string; url: string; reachable: boolean; detail?: string; }

export interface ScrapeOutcome {
  entry_id?: string | null; author?: string | null; channel?: Channel | string | null;
  category?: Category | null; outcome?: Outcome | null; url?: string | null;
  duplicate?: boolean; error?: string | null;
}
export interface ScrapeRun {
  run_id: string; status: "running" | "done" | "error"; source: string;
  collected: number; ingested: number; outcomes: ScrapeOutcome[];
  error?: string | null; started_at: string; finished_at?: string | null;
}
export interface LookupResult { platform?: string | null; post_url: string; likes?: number | null; comments?: number | null; }
export interface ReplyResult { platform?: string | null; post_url: string; message?: string | null; status: string; }
