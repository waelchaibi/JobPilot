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
import type {
  DocumentCollection,
  DocumentDetail,
  GenerationAccepted,
  GenerationRun,
} from "../types/document";
import type {
  ApplicationCollection,
  ApplicationEvent,
  ApplicationEventCollection,
  ApplicationRecord,
  InterviewPrepAccepted,
  InterviewPrepRun,
  NotificationCollection,
  NotificationRecord,
  WeeklyReport,
} from "../types/application";
import type { AuthStatus } from "../types/auth";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    credentials: "include",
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

export function listDocuments(jobId?: string): Promise<DocumentCollection> {
  const params = new URLSearchParams({ limit: "50" });
  if (jobId) {
    params.set("job_id", jobId);
  }
  return request<DocumentCollection>(`/api/v1/documents?${params.toString()}`);
}

export function getDocument(documentId: string): Promise<DocumentDetail> {
  return request<DocumentDetail>(`/api/v1/documents/${documentId}`);
}

export async function uploadDocument(file: File, documentType = "base_cv"): Promise<DocumentDetail> {
  const body = new FormData();
  body.append("file", file);
  body.append("document_type", documentType);
  const response = await fetch(`${API_BASE_URL}/api/v1/documents/upload`, {
    method: "POST",
    credentials: "include",
    body,
  });
  if (!response.ok) {
    let message = "The upload failed.";
    try {
      const payload = (await response.json()) as { detail?: { message?: string } };
      if (payload.detail?.message) {
        message = payload.detail.message;
      }
    } catch {
      message = "The upload failed.";
    }
    throw new Error(message);
  }
  return (await response.json()) as DocumentDetail;
}

export function generateDocuments(jobId: string): Promise<GenerationAccepted> {
  return request<GenerationAccepted>("/api/v1/documents/generate", {
    method: "POST",
    body: JSON.stringify({ job_id: jobId }),
  });
}

export function getGenerationRun(runId: string): Promise<GenerationRun> {
  return request<GenerationRun>(`/api/v1/documents/generation-runs/${runId}`);
}

export function approveDocument(
  documentId: string,
  acknowledgeUnsupportedClaims: boolean,
): Promise<DocumentDetail> {
  return request<DocumentDetail>(`/api/v1/documents/${documentId}/approve`, {
    method: "POST",
    body: JSON.stringify({ acknowledge_unsupported_claims: acknowledgeUnsupportedClaims }),
  });
}

export function rejectDocument(documentId: string): Promise<DocumentDetail> {
  return request<DocumentDetail>(`/api/v1/documents/${documentId}/reject`, {
    method: "POST",
  });
}

export function listApplications(status?: string): Promise<ApplicationCollection> {
  const params = new URLSearchParams({ limit: "50" });
  if (status) {
    params.set("status", status);
  }
  return request<ApplicationCollection>(`/api/v1/applications?${params.toString()}`);
}

export function createApplication(jobId: string, notes?: string): Promise<ApplicationRecord> {
  return request<ApplicationRecord>("/api/v1/applications", {
    method: "POST",
    body: JSON.stringify({ job_id: jobId, notes: notes || null }),
  });
}

export function getApplication(applicationId: string): Promise<ApplicationRecord> {
  return request<ApplicationRecord>(`/api/v1/applications/${applicationId}`);
}

export function updateApplication(
  applicationId: string,
  payload: { status?: string; notes?: string | null },
): Promise<ApplicationRecord> {
  return request<ApplicationRecord>(`/api/v1/applications/${applicationId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function listApplicationEvents(applicationId: string): Promise<ApplicationEventCollection> {
  return request<ApplicationEventCollection>(`/api/v1/applications/${applicationId}/events`);
}

export function addApplicationEvent(
  applicationId: string,
  payload: { event_type: string; description: string },
): Promise<ApplicationEvent> {
  return request<ApplicationEvent>(`/api/v1/applications/${applicationId}/events`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function scheduleFollowUp(
  applicationId: string,
  followUpAt: string,
  note?: string,
): Promise<ApplicationRecord> {
  return request<ApplicationRecord>(`/api/v1/applications/${applicationId}/follow-up`, {
    method: "POST",
    body: JSON.stringify({ follow_up_at: followUpAt, note: note || null }),
  });
}

export function queueInterviewPrep(applicationId: string): Promise<InterviewPrepAccepted> {
  return request<InterviewPrepAccepted>(`/api/v1/applications/${applicationId}/interview-prep`, {
    method: "POST",
  });
}

export function getInterviewPrepRun(runId: string): Promise<InterviewPrepRun> {
  return request<InterviewPrepRun>(`/api/v1/applications/interview-prep-runs/${runId}`);
}

export function getApplicationInterviewPrep(applicationId: string): Promise<InterviewPrepRun> {
  return request<InterviewPrepRun>(`/api/v1/applications/${applicationId}/interview-prep`);
}

export function listNotifications(): Promise<NotificationCollection> {
  return request<NotificationCollection>("/api/v1/notifications?limit=20");
}

export function markNotificationRead(notificationId: string): Promise<NotificationRecord> {
  return request<NotificationRecord>(`/api/v1/notifications/${notificationId}`, {
    method: "PATCH",
    body: JSON.stringify({ read: true }),
  });
}

export function getWeeklyReport(): Promise<WeeklyReport> {
  return request<WeeklyReport>("/api/v1/analytics/weekly");
}

export function getAuthStatus(): Promise<AuthStatus> {
  return request<AuthStatus>("/api/v1/auth/status");
}

export function login(username: string, password: string): Promise<AuthStatus> {
  return request<AuthStatus>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
}

export function logout(): Promise<AuthStatus> {
  return request<AuthStatus>("/api/v1/auth/logout", { method: "POST" });
}
