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
import type {
  EvalJobListItem,
  EvalMatch,
  EvalOverview,
  EvalProfileListItem,
} from "../types/evaluation";
import type {
  PreparationCompare,
  PreparationListItem,
  PreparationRun,
  PreparationRunAccepted,
  PreparationWorkspace,
} from "../types/preparation";
import type {
  ExecutionPolicy,
  ExecutionRun,
  ExecutionRunAccepted,
  ExecutionWorkspace,
} from "../types/execution";
import type { JobPilotBrowser } from "../types/browser";
import type {
  CvExtraction,
  MarketReport,
  CvFacts,
  Profile,
  SavedSearch,
  SearchAccepted,
  SearchQueryPayload,
  SearchResultCollection,
  SearchRun,
} from "../types/search";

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

export function startSearch(payload: SearchQueryPayload): Promise<SearchAccepted> {
  return request<SearchAccepted>("/api/v1/searches", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getSearchRun(runId: string): Promise<SearchRun> {
  return request<SearchRun>(`/api/v1/searches/${runId}`);
}

export function getSearchResults(runId: string): Promise<SearchResultCollection> {
  return request<SearchResultCollection>(`/api/v1/searches/${runId}/results`);
}

export function getMarketReport(runId: string): Promise<MarketReport> {
  return request<MarketReport>(`/api/v1/searches/${runId}/market-report`);
}

export function listSearchHistory(): Promise<{ items: SearchRun[]; total: number }> {
  return request<{ items: SearchRun[]; total: number }>("/api/v1/searches?limit=20");
}

export function listSavedSearches(): Promise<{ items: SavedSearch[]; total: number }> {
  return request<{ items: SavedSearch[]; total: number }>("/api/v1/searches/saved");
}

export function updateSavedSearch(
  savedSearchId: string,
  payload: { cadence?: string; enabled?: boolean; notify_in_app?: boolean },
): Promise<SavedSearch> {
  return request<SavedSearch>(`/api/v1/searches/saved/${savedSearchId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function getNotificationPreferences(): Promise<{
  in_app_on_search_complete: boolean;
  in_app_on_recurring_search: boolean;
}> {
  return request("/api/v1/searches/notification-preferences");
}

export function patchNotificationPreferences(payload: {
  in_app_on_search_complete?: boolean;
  in_app_on_recurring_search?: boolean;
}): Promise<{
  in_app_on_search_complete: boolean;
  in_app_on_recurring_search: boolean;
}> {
  return request("/api/v1/searches/notification-preferences", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function getProfile(): Promise<Profile> {
  return request<Profile>("/api/v1/profile");
}

export function patchProfile(payload: Record<string, unknown>): Promise<Profile> {
  return request<Profile>("/api/v1/profile", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function addSkill(name: string): Promise<{ id: string; name: string }> {
  return request<{ id: string; name: string }>("/api/v1/profile/skills", {
    method: "POST",
    body: JSON.stringify({ name }),
  });
}

export function extractCv(documentId: string): Promise<CvExtraction> {
  return request<CvExtraction>(`/api/v1/profile/cv/${documentId}/extract`, { method: "POST" });
}

export function verifyCv(
  runId: string,
  facts: CvFacts,
  overwriteExisting = false,
): Promise<CvExtraction> {
  return request<CvExtraction>(`/api/v1/profile/cv/extractions/${runId}/verify`, {
    method: "POST",
    body: JSON.stringify({ facts, confirm: true, overwrite_existing: overwriteExisting }),
  });
}

export function rejectCv(runId: string): Promise<CvExtraction> {
  return request<CvExtraction>(`/api/v1/profile/cv/extractions/${runId}/reject`, {
    method: "POST",
  });
}

export function evaluationCvUrl(profileKey: string): string {
  return `${API_BASE_URL}/api/v1/evaluation/profiles/${profileKey}/cv.pdf`;
}

export function evaluationCvPreviewUrl(profileKey: string): string {
  return `${API_BASE_URL}/api/v1/evaluation/profiles/${profileKey}/cv.png`;
}

export function getEvaluationOverview(): Promise<EvalOverview> {
  return request<EvalOverview>("/api/v1/evaluation/overview");
}

export function listEvaluationProfiles(): Promise<{ items: EvalProfileListItem[] }> {
  return request<{ items: EvalProfileListItem[] }>("/api/v1/evaluation/profiles");
}

export function getEvaluationProfile(profileKey: string): Promise<Record<string, unknown>> {
  return request<Record<string, unknown>>(`/api/v1/evaluation/profiles/${profileKey}`);
}

export function listEvaluationJobs(): Promise<{ items: EvalJobListItem[] }> {
  return request<{ items: EvalJobListItem[] }>("/api/v1/evaluation/jobs");
}

export function getEvaluationJob(jobKey: string): Promise<Record<string, unknown>> {
  return request<Record<string, unknown>>(`/api/v1/evaluation/jobs/${jobKey}`);
}

export function startEvaluationRun(): Promise<Record<string, unknown>> {
  return request<Record<string, unknown>>("/api/v1/evaluation/runs", { method: "POST" });
}

export function getEvaluationMatch(profileKey: string, jobKey: string): Promise<EvalMatch> {
  const params = new URLSearchParams({ profile_key: profileKey, job_key: jobKey });
  return request<EvalMatch>(`/api/v1/evaluation/matches?${params.toString()}`);
}

export function compareEvaluationCandidates(
  jobKey: string,
  profileKeys: string[],
): Promise<{ job_key: string; candidates: EvalMatch[] }> {
  return request<{ job_key: string; candidates: EvalMatch[] }>("/api/v1/evaluation/compare", {
    method: "POST",
    body: JSON.stringify({ job_key: jobKey, profile_keys: profileKeys }),
  });
}

export function compareEvaluationRankings(
  profileKeys: string[],
): Promise<{ rankings: Record<string, Array<Record<string, unknown>>> }> {
  return request<{ rankings: Record<string, Array<Record<string, unknown>>> }>(
    "/api/v1/evaluation/rankings/compare",
    {
      method: "POST",
      body: JSON.stringify({ profile_keys: profileKeys }),
    },
  );
}

export function markEvaluationJudgement(payload: {
  profile_key: string;
  job_key: string;
  kind: "false_positive" | "false_negative";
  note?: string;
}): Promise<Record<string, unknown>> {
  return request<Record<string, unknown>>("/api/v1/evaluation/judgements", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function exportEvaluation(): Promise<Record<string, unknown>> {
  return request<Record<string, unknown>>("/api/v1/evaluation/export");
}

export function resetEvaluationLab(): Promise<Record<string, unknown>> {
  return request<Record<string, unknown>>("/api/v1/evaluation/lab/reset", { method: "POST" });
}

export function createPreparation(jobId: string): Promise<PreparationWorkspace> {
  return request<PreparationWorkspace>(`/api/v1/jobs/${jobId}/preparations`, { method: "POST" });
}

export function getPreparation(preparationId: string): Promise<PreparationWorkspace> {
  return request<PreparationWorkspace>(`/api/v1/preparations/${preparationId}`);
}

export function listPreparations(
  jobId?: string,
): Promise<{ items: PreparationListItem[]; total: number }> {
  const params = new URLSearchParams({ limit: "50" });
  if (jobId) {
    params.set("job_id", jobId);
  }
  return request<{ items: PreparationListItem[]; total: number }>(
    `/api/v1/preparations?${params.toString()}`,
  );
}

export function generatePreparation(preparationId: string): Promise<PreparationRunAccepted> {
  return request<PreparationRunAccepted>(`/api/v1/preparations/${preparationId}/generate`, {
    method: "POST",
  });
}

export function getPreparationRun(runId: string): Promise<PreparationRun> {
  return request<PreparationRun>(`/api/v1/preparations/runs/${runId}`);
}

export function comparePreparation(preparationId: string): Promise<PreparationCompare> {
  return request<PreparationCompare>(`/api/v1/preparations/${preparationId}/compare`);
}

export function patchPreparationAnswers(
  preparationId: string,
  answers: Array<{ question_key: string; answer_text: string }>,
): Promise<PreparationWorkspace> {
  return request<PreparationWorkspace>(`/api/v1/preparations/${preparationId}/answers`, {
    method: "PATCH",
    body: JSON.stringify({ answers }),
  });
}

export function reviewPreparation(preparationId: string): Promise<PreparationWorkspace> {
  return request<PreparationWorkspace>(`/api/v1/preparations/${preparationId}/review`, {
    method: "POST",
  });
}

export function markPreparationReady(preparationId: string): Promise<PreparationWorkspace> {
  return request<PreparationWorkspace>(`/api/v1/preparations/${preparationId}/ready`, {
    method: "POST",
  });
}

export async function downloadPreparationPdf(
  preparationId: string,
  documentId: string,
): Promise<Blob> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/preparations/${preparationId}/documents/${documentId}/pdf`,
    { credentials: "include" },
  );
  if (!response.ok) {
    throw new Error("The PDF could not be downloaded.");
  }
  return response.blob();
}

export function getExecutionPolicy(): Promise<ExecutionPolicy> {
  return request<ExecutionPolicy>("/api/v1/execution/policy");
}

export function updateExecutionPolicy(payload: {
  mode?: string;
  paused?: boolean;
  disabled?: boolean;
}): Promise<ExecutionPolicy> {
  return request<ExecutionPolicy>("/api/v1/execution/policy", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function createExecution(preparationId: string): Promise<ExecutionWorkspace> {
  return request<ExecutionWorkspace>(`/api/v1/preparations/${preparationId}/executions`, {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export function getExecution(executionId: string): Promise<ExecutionWorkspace> {
  return request<ExecutionWorkspace>(`/api/v1/executions/${executionId}`);
}

export function startExecution(executionId: string): Promise<ExecutionRunAccepted> {
  return request<ExecutionRunAccepted>(`/api/v1/executions/${executionId}/start`, {
    method: "POST",
  });
}

export function resumeExecution(executionId: string): Promise<ExecutionRunAccepted> {
  return request<ExecutionRunAccepted>(`/api/v1/executions/${executionId}/resume`, {
    method: "POST",
  });
}

export function getExecutionRun(runId: string): Promise<ExecutionRun> {
  return request<ExecutionRun>(`/api/v1/executions/runs/${runId}`);
}

export function saveExecutionAnswers(
  executionId: string,
  answers: Array<{ field_key: string; answer_text: string }>,
): Promise<ExecutionWorkspace> {
  return request<ExecutionWorkspace>(`/api/v1/executions/${executionId}/answers`, {
    method: "POST",
    body: JSON.stringify({ answers }),
  });
}

export function authorizeExecution(executionId: string): Promise<ExecutionWorkspace> {
  return request<ExecutionWorkspace>(`/api/v1/executions/${executionId}/authorize`, {
    method: "POST",
  });
}

export function submitExecution(executionId: string): Promise<ExecutionRunAccepted> {
  return request<ExecutionRunAccepted>(`/api/v1/executions/${executionId}/submit`, {
    method: "POST",
  });
}

export function pauseExecution(executionId: string): Promise<ExecutionWorkspace> {
  return request<ExecutionWorkspace>(`/api/v1/executions/${executionId}/pause`, {
    method: "POST",
  });
}

export function cancelExecution(executionId: string): Promise<ExecutionWorkspace> {
  return request<ExecutionWorkspace>(`/api/v1/executions/${executionId}/cancel`, {
    method: "POST",
  });
}

export function executionScreenshotUrl(executionId: string, evidenceId: string): string {
  return `${API_BASE_URL}/api/v1/executions/${executionId}/evidence/${evidenceId}/screenshot`;
}

export function getBrowser(): Promise<JobPilotBrowser> {
  return request<JobPilotBrowser>("/api/v1/browser");
}

export function startBrowser(): Promise<JobPilotBrowser> {
  return request<JobPilotBrowser>("/api/v1/browser/start", { method: "POST" });
}

export function stopBrowser(): Promise<JobPilotBrowser> {
  return request<JobPilotBrowser>("/api/v1/browser/stop", { method: "POST" });
}

export function restartBrowser(): Promise<JobPilotBrowser> {
  return request<JobPilotBrowser>("/api/v1/browser/restart", { method: "POST" });
}

export function openBrowserUrl(url: string): Promise<JobPilotBrowser> {
  return request<JobPilotBrowser>("/api/v1/browser/open", {
    method: "POST",
    body: JSON.stringify({ url }),
  });
}

export function confirmBrowserLogin(): Promise<JobPilotBrowser> {
  return request<JobPilotBrowser>("/api/v1/browser/confirm-login", { method: "POST" });
}
