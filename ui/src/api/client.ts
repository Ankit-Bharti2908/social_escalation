import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type {
  CaseDetail, CaseRow, Cluster, NewComplaint, ReviewRow, ReviewState, ReviewStats,
  Snapshot, Summary,
} from "../types";

async function get<T>(url: string): Promise<T> {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${r.status} ${url}`);
  return r.json();
}

async function post<T>(url: string, body?: unknown): Promise<T> {
  const r = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    const detail = await r.json().catch(() => ({}));
    throw new Error(detail?.detail || `${r.status} ${url}`);
  }
  return r.json();
}

export function useQueue(params: Record<string, string> = {}) {
  const qs = new URLSearchParams(params).toString();
  return useQuery({
    queryKey: ["queue", params],
    queryFn: () => get<{ count: number; cases: CaseRow[] }>(`/api/queue?${qs}`),
  });
}

export const useCase = (id?: string) =>
  useQuery({ enabled: !!id, queryKey: ["case", id], queryFn: () => get<CaseDetail>(`/api/case/${id}`) });

export const useReview = (id?: string) =>
  useQuery({ enabled: !!id, queryKey: ["review", id], queryFn: () => get<ReviewState>(`/api/review/${id}`) });

export const useSummary = () =>
  useQuery({ queryKey: ["summary"], queryFn: () => get<Summary>("/api/analytics/summary") });
export const useTrendByDay = () =>
  useQuery({ queryKey: ["trendByDay"], queryFn: () => get<{ trend: any[] }>("/api/analytics/trend") });
export const useChannels = () =>
  useQuery({ queryKey: ["channels"], queryFn: () => get<{ channels: any[] }>("/api/analytics/channels") });
export const useDismissals = () =>
  useQuery({ queryKey: ["dismissals"], queryFn: () => get<{ dismissals: Record<string, number> }>("/api/analytics/dismissals") });
export const useOwners = () =>
  useQuery({ queryKey: ["owners"], queryFn: () => get<{ owners: Record<string, number> }>("/api/analytics/owners") });
export const usePriorityDist = () =>
  useQuery({ queryKey: ["priorityDist"], queryFn: () => get<{ distribution: { band: string; count: number }[] }>("/api/analytics/priority") });
export const useIssues = () =>
  useQuery({ queryKey: ["issues"], queryFn: () => get<{ issues: Record<string, number> }>("/api/analytics/issues") });

export const useClassificationReview = () =>
  useQuery({
    queryKey: ["classificationReview"],
    queryFn: () => get<{ count: number; rows: ReviewRow[]; stats: ReviewStats }>("/api/classification-review"),
  });

export const useTrends = () =>
  useQuery({ queryKey: ["trends"], queryFn: () => get<{ count: number; trends: Cluster[] }>("/api/trends") });
export const useTrend = (id?: string) =>
  useQuery({ enabled: !!id, queryKey: ["trend", id], queryFn: () => get<{ cluster: Cluster; members: CaseRow[] }>(`/api/trends/${id}`) });

export const useEngagement = (id?: string) =>
  useQuery({
    enabled: !!id, queryKey: ["engagement", id],
    queryFn: () => get<{ snapshots: Snapshot[]; metrics: Record<string, number> }>(`/api/case/${id}/engagement`),
  });

export function useCreateComplaint() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: NewComplaint) =>
      post<{ case_id: string; cluster_id: string; status: string; priority: number }>("/api/complaints", body),
    onSuccess: () => qc.invalidateQueries(),
  });
}

export function useAddEngagement(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { likes: number; comments: number; shares: number; views: number }) =>
      post(`/api/case/${id}/engagement`, body),
    onSuccess: () => qc.invalidateQueries(),
  });
}

export function useReviewDecision(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (d: { action: string; edits?: Record<string, unknown> }) =>
      post<{ status: string }>(`/api/review/${id}`, d),
    onSuccess: () => qc.invalidateQueries(),
  });
}

export function usePostOutreach(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { message: string }) =>
      post<{ case_id: string; channel: string; result: Record<string, unknown> }>(
        `/api/case/${id}/outreach`, body),
    onSuccess: () => qc.invalidateQueries(),
  });
}

export function useResolveIdentity(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { identifier: string; kind?: string }) =>
      post<{ case_id: string; status: string; route: string }>(`/api/case/${id}/resolve`, body),
    onSuccess: () => qc.invalidateQueries(),
  });
}
