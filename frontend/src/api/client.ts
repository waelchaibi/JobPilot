import type {
  JobCollection,
  JobDetail,
  JobImportPayload,
  JobImportResponse,
  JobStatus,
} from "../types/job";
import type {
  MatchCollection,
  MatchDetail,
  MatchHistory,
  MatchRun,
  MatchRunAccepted,
  MatchSettings,
} from "../types/match";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    let message = "The request failed.";
    try {
      const body = (await response.json()) as { detail?: { message?: string } };
      if (body.detail?.message) {
        message = body.detail.message;
      }
    } catch {
      message = "The request failed.";
    }
    throw new Error(message);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export function listJobs(status?: JobStatus | "all", minimumScore?: number): Promise<JobCollection> {
  const params = new URLSearchParams({ limit: "50", sort: "first_seen_at", order: "desc" });
  if (status && status !== "all") {
    params.set("status", status);
  }
  if (minimumScore !== undefined) {
    params.set("minimum_score", String(minimumScore));
  }
  return request<JobCollection>(`/api/v1/jobs?${params.toString()}`);
}

export function getJob(jobId: string): Promise<JobDetail> {
  return request<JobDetail>(`/api/v1/jobs/${jobId}`);
}

export function importJob(payload: JobImportPayload): Promise<JobImportResponse> {
  return request<JobImportResponse>("/api/v1/jobs/import", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function shortlistJob(jobId: string): Promise<JobDetail> {
  return request<JobDetail>(`/api/v1/jobs/${jobId}/shortlist`, { method: "POST" });
}

export function dismissJob(jobId: string, reason?: string): Promise<JobDetail> {
  return request<JobDetail>(`/api/v1/jobs/${jobId}/dismiss`, {
    method: "POST",
    body: JSON.stringify({ reason: reason || null }),
  });
}

export function listMatches(minimumScore?: number): Promise<MatchCollection> {
  const params = new URLSearchParams({
    limit: "50",
    sort: "overall_score",
    order: "desc",
  });
  if (minimumScore !== undefined) {
    params.set("minimum_score", String(minimumScore));
  }
  return request<MatchCollection>(`/api/v1/matches?${params.toString()}`);
}

export function getMatch(matchId: string): Promise<MatchDetail> {
  return request<MatchDetail>(`/api/v1/matches/${matchId}`);
}

export function listJobMatchHistory(jobId: string): Promise<MatchHistory> {
  return request<MatchHistory>(`/api/v1/jobs/${jobId}/matches`);
}

export function recalculateMatches(jobId?: string): Promise<MatchRunAccepted> {
  return request<MatchRunAccepted>("/api/v1/matches/recalculate", {
    method: "POST",
    body: JSON.stringify(jobId ? { job_id: jobId } : {}),
  });
}

export function getMatchRun(runId: string): Promise<MatchRun> {
  return request<MatchRun>(`/api/v1/matches/runs/${runId}`);
}

export function getMatchSettings(): Promise<MatchSettings> {
  return request<MatchSettings>("/api/v1/matches/settings");
}

export function updateMatchSettings(weights: Record<string, number>): Promise<MatchSettings> {
  return request<MatchSettings>("/api/v1/matches/settings", {
    method: "PUT",
    body: JSON.stringify({ weights }),
  });
}
