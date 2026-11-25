import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type {
  AnalyticsSummary, CaseDetail, CaseRow, ConnectorService, LookupResult,
  RcaAnalysis, Reply, ReplyResult, RunTrace, ScrapeRun, TimeseriesPoint,
} from "../types";

async function getJSON<T>(url: string): Promise<T> {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${r.status}: ${await r.text()}`);
  return r.json();
}
async function postJSON<T>(url: string, body: unknown): Promise<T> {
  const r = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(`${r.status}: ${await r.text()}`);
  return r.json();
}

type CaseParams = {
  sort?: string; category?: string; outcome?: string; channel?: string;
  band?: string; limit?: number; offset?: number;
};

export function useCases(params: CaseParams = {}) {
  const qs = new URLSearchParams(
    Object.entries(params).filter(([, v]) => v != null && v !== "").map(([k, v]) => [k, String(v)]),
  ).toString();
  return useQuery({
    queryKey: ["cases", params],
    queryFn: () => getJSON<CaseRow[]>(`/api/cases${qs ? `?${qs}` : ""}`),
  });
}

export function useCaseDetail(id?: string) {
  return useQuery({
    queryKey: ["case", id],
    queryFn: () => getJSON<CaseDetail>(`/api/entries/${id}/case`),
    enabled: !!id,
  });
}

// Save an operator-edited reply body without posting it.
export function useSaveReplyDraft(id?: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (message: string) => postJSON<Reply>(`/api/entries/${id}/reply/draft`, { message }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["case", id] }),
  });
}

// Publish the case's reply on its channel (one-click, confirm-gated in the UI).
export function usePostReply(id?: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (message?: string) =>
      postJSON<Reply>(`/api/entries/${id}/reply/post`, message != null ? { message } : {}),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["case", id] });
      qc.invalidateQueries({ queryKey: ["cases"] });
    },
  });
}

type ManualResolveBody = {
  lead_id?: string; policy_no?: string; registration_number?: string;
  insured_name?: string; product?: string;
};

// Human-resolve an ambiguous identity (pick a candidate or enter details) → runs RCA.
export function useResolveManual(id?: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: ManualResolveBody) => postJSON<CaseDetail>(`/api/entries/${id}/resolve/manual`, body),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["case", id] });
      qc.invalidateQueries({ queryKey: ["cases"] });
      qc.invalidateQueries({ queryKey: ["summary"] });
    },
  });
}

export function useTrace(id?: string) {
  return useQuery({
    queryKey: ["trace", id],
    queryFn: () => getJSON<RunTrace>(`/api/entries/${id}/trace`),
    enabled: !!id,
  });
}

export function useSummary() {
  return useQuery({ queryKey: ["summary"], queryFn: () => getJSON<AnalyticsSummary>("/api/analytics/summary") });
}

export function useTimeseries(days = 30) {
  return useQuery({ queryKey: ["timeseries", days], queryFn: () => getJSON<TimeseriesPoint[]>(`/api/analytics/timeseries?days=${days}`) });
}

export function useRca(leadId?: string) {
  return useQuery({
    queryKey: ["rca", leadId],
    queryFn: () => getJSON<RcaAnalysis>(`/api/rca/${leadId}`),
    enabled: !!leadId,
  });
}

export function usePipeline() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: Record<string, unknown>) => postJSON("/api/pipeline", payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["cases"] });
      qc.invalidateQueries({ queryKey: ["summary"] });
      qc.invalidateQueries({ queryKey: ["timeseries"] });
    },
  });
}

// ── Source connector ────────────────────────────────────────────────────────
export function useConnectors() {
  return useQuery({
    queryKey: ["connectors"],
    queryFn: () => getJSON<ConnectorService[]>("/api/connectors"),
    refetchInterval: 15000,
  });
}

type ScrapeBody = { source: string; terms?: string[]; max_age_minutes?: number; store?: boolean };

export function useStartScrape() {
  return useMutation({
    mutationFn: (body: ScrapeBody) => postJSON<ScrapeRun>("/api/connectors/scrape", body),
  });
}

export function useScrapeRun(runId?: string) {
  return useQuery({
    queryKey: ["scrape-run", runId],
    queryFn: () => getJSON<ScrapeRun>(`/api/connectors/scrape/${runId}`),
    enabled: !!runId,
    refetchInterval: (q) => (q.state.data?.status === "running" ? 1500 : false),
  });
}

export function useLookup() {
  return useMutation({
    mutationFn: (p: { post_url: string; platform?: string }) => {
      const qs = new URLSearchParams({ post_url: p.post_url, ...(p.platform ? { platform: p.platform } : {}) }).toString();
      return getJSON<LookupResult>(`/api/connectors/lookup?${qs}`);
    },
  });
}

export function useReply() {
  return useMutation({
    mutationFn: (p: { post_url: string; message: string; platform?: string }) =>
      postJSON<ReplyResult>("/api/connectors/reply", p),
  });
}
