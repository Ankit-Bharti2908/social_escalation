export interface CaseRow {
  case_id: string;
  mention_id?: string;
  source?: string;
  sub_source?: string;
  author?: string;
  text?: string;
  status: string;
  workable?: number;
  product?: string;
  issue_type?: string;
  sub_issue_type?: string;
  severity?: number;
  sentiment?: string;
  dismissal_reason?: string;
  identity_tier?: number;
  route?: string;
  fault?: string;
  proposed_owner?: string;
  confidence?: number;
  is_grievance?: number;
  grievance_id?: string;
  // social-intake + tracking
  post_url?: string;
  author_followers?: number;
  topic_label?: string;
  summary?: string;
  cluster_id?: string;
  posted_at?: string;
  likes?: number;
  comments?: number;
  shares?: number;
  views?: number;
  engagement_total?: number;
  last_engagement_at?: string;
  velocity?: number;
  attention?: number;
  virality?: number;
  trending?: number;
  priority?: number;
  resolved?: number;
  created_at?: string;
  updated_at?: string;
}

export interface TraceEvent {
  rowid: number;
  event_id: string;
  case_id: string;
  ts: string;
  node: string;
  phase: string;
  kind: string;
  summary: string;
  data: Record<string, any>;
  evidence_ids: string[];
  iter: number;
  model?: string;
}

export interface Evidence {
  evidence_id: string;
  source_system: string;
  field: string;
  value: string;
  fetched_at: string;
}

export interface CausalClaim {
  statement: string;
  cites: string[];
  sop_step?: string | null;
}

export interface Verdict {
  case_id: string;
  root_cause: string;
  causal_chain: CausalClaim[];
  fault: string;
  proposed_owner: string;
  confidence: number;
  status: string;
  is_grievance: boolean;
  draft_reply: string;
}

export interface ConfidenceComponents {
  composite: number;
  sop_adherence_certainty: number;
  evidence_completeness: number;
  identity_certainty: number;
  llm_self_confidence: number;
}

export interface Attachment {
  kind: string;
  url: string;
  caption: string;
}

export interface SocialComment {
  author: string;
  text: string;
  likes: number;
}

export interface Post {
  case_id: string;
  post_url?: string;
  platform?: string;
  author_handle?: string;
  author_name?: string;
  author_followers?: number;
  content?: string;
  attachments: Attachment[];
  top_comments: SocialComment[];
  topic_label?: string;
  topic_keywords: string[];
  summary?: string;
  posted_at?: string;
}

export interface Snapshot {
  id: number;
  case_id: string;
  captured_at: string;
  likes: number;
  comments: number;
  shares: number;
  views: number;
  total: number;
}

export interface Cluster {
  cluster_id: string;
  label?: string;
  signature?: string;
  origin_case_id?: string;
  size: number;
  total_engagement: number;
  velocity: number;
  virality: number;
  priority: number;
  status: string;
  created_at?: string;
  updated_at?: string;
}

export interface CaseDetail {
  case: CaseRow;
  events: TraceEvent[];
  post?: Post;
  snapshots: Snapshot[];
  cluster?: Cluster;
  cluster_size?: number;
  verdict?: Verdict;
  evidence: Evidence[];
  identity?: any;
  adherence?: any;
  confidence?: ConfidenceComponents;
  tripwire?: { escalate: boolean; reasons: string[] };
  feasibility?: { in_policy: boolean | null; rationale: string; fault_hint?: string };
  draft?: string;
  paused?: boolean;
}

export interface Summary {
  total_cases: number;
  workable: number;
  active: number;
  awaiting: number;
  by_status: Record<string, number>;
  by_route: Record<string, number>;
  by_fault: Record<string, number>;
  grievances: number;
  trending: number;
  high_priority: number;
  total_engagement: number;
  clusters: number;
  reposted_trends: number;
  auto_post_rate: number;
  escalate_rate: number;
}

export interface InterruptPacket {
  kind?: string; // "identifier_request" | (hitl packet has no kind)
  requested?: string; // second-factor kind: registered_phone | policy_last4 | dob
  candidates?: string[];
  channel?: string;
  outreach_draft?: string;
  [k: string]: unknown;
}

export interface ReviewState {
  case_id: string;
  paused: boolean;
  packet: InterruptPacket | null;
  values: any;
}

export interface ReviewRow {
  case_id: string;
  ticket: number;
  platform: string;
  post_url: string;
  author: string;
  content: string;
  human_workable: boolean;
  human_label: string;
  human_sentiment: string;
  ours_workable: boolean;
  ours_status: string;
  product?: string;
  issue_type?: string;
  sub_issue_type?: string;
  severity?: number;
  ours_sentiment?: string;
  priority?: number;
  dismissal_reason?: string;
  agree: boolean;
}

export interface ReviewStats {
  total: number;
  agree: number;
  agree_pct: number;
  confusion: { tp: number; fn: number; fp: number; tn: number };
  human_workable: number;
  ours_workable: number;
  issue_mix: Record<string, number>;
}

export interface NewComplaint {
  post_url: string;
  platform: string;
  author_handle: string;
  author_name: string;
  author_followers?: number;
  content: string;
  posted_at?: string;
  attachments: Attachment[];
  engagement: { likes: number; comments: number; shares: number; views: number };
}
