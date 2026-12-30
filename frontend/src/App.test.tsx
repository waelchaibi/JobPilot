import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "./App";
import type { JobDetail } from "./types/job";
import type { MatchDetail } from "./types/match";

const job: JobDetail = {
  id: "11111111-1111-1111-1111-111111111111",
  source_id: "22222222-2222-2222-2222-222222222222",
  external_id: null,
  canonical_url: null,
  title: "Junior Data Engineer",
  company_name: "Example Analytics",
  location_text: "Lyon, France",
  country: "FR",
  work_arrangement: null,
  contract_type: null,
  seniority: null,
  status: "new",
  published_at: null,
  first_seen_at: "2026-12-23T08:00:00Z",
  last_seen_at: "2026-12-23T08:00:00Z",
  created_at: "2026-12-23T08:00:00Z",
  updated_at: "2026-12-23T08:00:00Z",
  salary_min: null,
  salary_max: null,
  salary_currency: null,
  salary_period: null,
  language_requirements: [],
  original_description: "Original pasted listing.",
  description_hash: "abc",
  source_metadata: { untrusted: true, import_method: "text" },
  dismiss_reason: null,
};

const match: MatchDetail = {
  id: "33333333-3333-3333-3333-333333333333",
  job_id: job.id,
  candidate_id: "44444444-4444-4444-4444-444444444444",
  title: "Junior Data Engineer",
  company_name: "Example Analytics",
  location_text: "Lyon, France",
  country: "FR",
  job_status: "new",
  overall_score: 82.5,
  coverage: 75,
  recommendation: "prioritize",
  scoring_version: "1.0",
  score_disclaimer:
    "This score is a prioritization aid for ranking opportunities. It is not a probability of interview, hiring, or success.",
  score_is_hiring_probability: false,
  created_at: "2026-12-23T08:00:00Z",
  score_breakdown: {
    technical_skills: 100,
    experience_alignment: null,
    seniority_alignment: 100,
    location_contract: 100,
    languages: null,
    salary: null,
  },
  strengths: ["Required skill Python is a exact match."],
  gaps: [],
  unknowns: ["Job salary is unknown."],
  concerns: [],
  evidence_refs: [
    {
      entity_type: "skill",
      entity_id: "55555555-5555-5555-5555-555555555555",
      label: "Python",
      detail: "Candidate-listed skill; proficiency is self-assessed when present.",
    },
  ],
  profile_snapshot_version: "profile-hash",
  job_snapshot_version: "job-hash",
  weights_snapshot: {
    technical_skills: 35,
    experience_alignment: 20,
    seniority_alignment: 15,
    location_contract: 15,
    languages: 10,
    salary: 5,
  },
  match_run_id: "66666666-6666-6666-6666-666666666666",
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const searchRun = {
  id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
  saved_search_id: "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
  status: "succeeded",
  stage: "completed",
  trigger_type: "manual",
  query: { role: "AI Engineer", locations: ["France", "Luxembourg"] },
  progress: { stage: "completed" },
  discovered_count: 3,
  normalized_count: 2,
  duplicate_count: 1,
  analyzed_count: 2,
  scored_count: 2,
  result_count: 2,
  error_code: null,
  error_summary: null,
  sources: [
    {
      id: "cccccccc-cccc-cccc-cccc-cccccccccccc",
      source_id: "dddddddd-dddd-dddd-dddd-dddddddddddd",
      status: "succeeded",
      fetched_count: 3,
      kept_count: 2,
      attribution: "Fixture success",
      error_code: null,
      error_summary: null,
    },
  ],
};

function stubSearchApis(url: string, init?: RequestInit): Response | null {
  if (url.includes("/api/v1/searches/notification-preferences")) {
    return jsonResponse({
      in_app_on_search_complete: true,
      in_app_on_recurring_search: true,
    });
  }
  if (url.endsWith("/api/v1/searches/saved")) {
    return jsonResponse({
      items: [
        {
          id: searchRun.saved_search_id,
          name: "AI Engineer · France, Luxembourg",
          query: searchRun.query,
          cadence: "none",
          enabled: true,
          notify_in_app: true,
          last_run_at: null,
        },
      ],
      total: 1,
    });
  }
  if (url.includes("/api/v1/searches?") || url.endsWith("/api/v1/searches")) {
    if (init?.method === "POST") {
      return jsonResponse(
        {
          run_id: searchRun.id,
          status: "queued",
          stage: "started",
          saved_search_id: searchRun.saved_search_id,
          task_id: "task-1",
        },
        202,
      );
    }
    return jsonResponse({ items: [searchRun], total: 1, skip: 0, limit: 20 });
  }
  if (url.endsWith(`/api/v1/searches/${searchRun.id}`)) {
    return jsonResponse(searchRun);
  }
  if (url.endsWith(`/api/v1/searches/${searchRun.id}/results`)) {
    return jsonResponse({
      items: [
        {
          job_id: job.id,
          match_id: match.id,
          rank: 1,
          junior_priority: true,
          overall_score: 82.5,
          coverage: 50,
          title: "Junior AI Engineer",
          company_name: "Example Analytics",
          location_text: "Paris, France",
          country: "FR",
          seniority: "junior",
          work_arrangement: null,
          canonical_url: "https://jobs.example.test/ai-engineer",
          source_urls: ["https://jobs.example.test/ai-engineer"],
          source_name: "Fixture success",
          attribution: ["Fixture success"],
          score_disclaimer: match.score_disclaimer,
          score_is_hiring_probability: false,
          strengths: ["Required skill Python is a exact match."],
          gaps: [],
          unknowns: ["Job salary is unknown."],
          recommendation: "prioritize",
        },
      ],
      total: 1,
      run_id: searchRun.id,
      score_disclaimer: match.score_disclaimer,
      score_is_hiring_probability: false,
    });
  }
  if (url.endsWith(`/api/v1/searches/${searchRun.id}/market-report`)) {
    return jsonResponse({
      id: "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee",
      search_run_id: searchRun.id,
      payload: {
        coverage: { sources_queried: 1, sources_succeeded: 1, sources_failed: 0 },
        observed: {
          result_count: 1,
          discovered_count: 3,
          analyzed_count: 1,
          duplicates_removed: 1,
          junior_or_graduate_listings: 1,
          skills: [{ name: "python", count: 1, source: "extracted" }],
          seniority: [{ name: "junior", count: 1 }],
          countries: [{ name: "FR", count: 1 }],
          locations: [{ name: "Paris, France", count: 1 }],
          salary_coverage_count: 0,
          salary_unknown_count: 1,
        },
        candidate_insights: ["python appears in 1 ranked listings and is recorded on the candidate profile."],
        estimates: [{ label: "estimate", text: "No salaries were listed in this result set." }],
        recommendations: ["Use match explanations to decide what to shortlist."],
        recommendation_disclaimer:
          "Recommendations are separate from observed listing data and are not hiring advice.",
      },
      created_at: "2026-12-23T08:00:00Z",
    });
  }
  if (url.includes("/api/v1/searches/saved/")) {
    return jsonResponse({
      id: searchRun.saved_search_id,
      name: "AI Engineer · France, Luxembourg",
      query: searchRun.query,
      cadence: "daily",
      enabled: true,
      notify_in_app: true,
      last_run_at: null,
    });
  }
  return null;
}

describe("Job explorer", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const searchResponse = stubSearchApis(url, init);
        if (searchResponse) {
          return searchResponse;
        }
        if (url.endsWith("/api/v1/auth/status")) {
          return jsonResponse({ auth_required: false, authenticated: true, username: null });
        }
        if (url.includes("/api/v1/matches?") || url.endsWith("/api/v1/matches")) {
          return jsonResponse({
            items: [],
            total: 0,
            skip: 0,
            limit: 50,
            score_disclaimer: match.score_disclaimer,
            score_is_hiring_probability: false,
          });
        }
        if (url.endsWith("/api/v1/matches/settings")) {
          return jsonResponse({
            scoring_version: "1.0",
            weights: match.weights_snapshot,
            default_weights: match.weights_snapshot,
            score_disclaimer: match.score_disclaimer,
            score_is_hiring_probability: false,
            semantic_matching: "Scoring version 1.0 is deterministic.",
          });
        }
        if (url.includes("/api/v1/jobs?") || url.endsWith("/api/v1/jobs")) {
          return jsonResponse({ items: [], total: 0, skip: 0, limit: 50 });
        }
        if (url.endsWith("/api/v1/jobs/import") && init?.method === "POST") {
          return jsonResponse({ created: true, job }, 201);
        }
        if (url.endsWith(`/api/v1/jobs/${job.id}`) && (!init?.method || init.method === "GET")) {
          return jsonResponse(job);
        }
        if (url.endsWith(`/api/v1/jobs/${job.id}/shortlist`)) {
          return jsonResponse({ ...job, status: "shortlisted" });
        }
        if (url.endsWith(`/api/v1/jobs/${job.id}/dismiss`)) {
          return jsonResponse({
            ...job,
            status: "dismissed",
            dismiss_reason: "Not a fit for this search.",
          });
        }
        return jsonResponse({ detail: { message: "Unhandled request" } }, 500);
      }),
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("imports, inspects, shortlists, and dismisses a job", async () => {
    const user = userEvent.setup();
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Job explorer" }));

    expect(await screen.findByText("No jobs imported yet.")).toBeInTheDocument();

    await user.type(screen.getByLabelText("Title"), "Junior Data Engineer");
    await user.type(screen.getByLabelText("Original description"), "Original pasted listing.");
    await user.click(screen.getByRole("button", { name: "Import job" }));

    expect(await screen.findByText("Job imported.")).toBeInTheDocument();
    expect(screen.getByText("Original pasted listing.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Shortlist" }));
    await waitFor(() => {
      expect(screen.getByText("Job shortlisted.")).toBeInTheDocument();
    });
    expect(screen.getByText("Status: shortlisted")).toBeInTheDocument();

    await user.type(screen.getByLabelText("Optional dismiss reason"), "Not a fit for this search.");
    await user.click(screen.getByRole("button", { name: "Dismiss" }));
    await waitFor(() => {
      expect(screen.getByText("Job dismissed.")).toBeInTheDocument();
    });
    expect(screen.getByText("Status: dismissed")).toBeInTheDocument();
    expect(screen.getByText("Dismiss reason: Not a fit for this search.")).toBeInTheDocument();
  });

  it("shows a duplicate-import message when the API keeps the existing record", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const searchResponse = stubSearchApis(url, init);
        if (searchResponse) {
          return searchResponse;
        }
        if (url.endsWith("/api/v1/auth/status")) {
          return jsonResponse({ auth_required: false, authenticated: true, username: null });
        }
        if (url.includes("/api/v1/matches?") || url.endsWith("/api/v1/matches")) {
          return jsonResponse({
            items: [],
            total: 0,
            skip: 0,
            limit: 50,
            score_disclaimer: match.score_disclaimer,
            score_is_hiring_probability: false,
          });
        }
        if (url.endsWith("/api/v1/matches/settings")) {
          return jsonResponse({
            scoring_version: "1.0",
            weights: match.weights_snapshot,
            default_weights: match.weights_snapshot,
            score_disclaimer: match.score_disclaimer,
            score_is_hiring_probability: false,
            semantic_matching: "Scoring version 1.0 is deterministic.",
          });
        }
        if (url.includes("/api/v1/jobs?") || url.endsWith("/api/v1/jobs")) {
          return jsonResponse({ items: [job], total: 1, skip: 0, limit: 50 });
        }
        if (url.endsWith("/api/v1/jobs/import") && init?.method === "POST") {
          return jsonResponse({ created: false, job }, 200);
        }
        return jsonResponse(job);
      }),
    );

    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Job explorer" }));
    await user.type(screen.getByLabelText("Original description"), "Original pasted listing.");
    await user.click(screen.getByRole("button", { name: "Import job" }));
    expect(
      await screen.findByText("This job was already imported. The existing record was kept."),
    ).toBeInTheDocument();
  });
});

describe("Ranked dashboard", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows a score breakdown that is not labeled as a hiring probability", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const searchResponse = stubSearchApis(url, init);
        if (searchResponse) {
          return searchResponse;
        }
        if (url.endsWith("/api/v1/auth/status")) {
          return jsonResponse({ auth_required: false, authenticated: true, username: null });
        }
        if (url.includes("/api/v1/matches?") || url.endsWith("/api/v1/matches")) {
          return jsonResponse({
            items: [match],
            total: 1,
            skip: 0,
            limit: 50,
            score_disclaimer: match.score_disclaimer,
            score_is_hiring_probability: false,
          });
        }
        if (url.endsWith("/api/v1/matches/settings")) {
          return jsonResponse({
            scoring_version: "1.0",
            weights: match.weights_snapshot,
            default_weights: match.weights_snapshot,
            score_disclaimer: match.score_disclaimer,
            score_is_hiring_probability: false,
            semantic_matching: "Scoring version 1.0 is deterministic.",
          });
        }
        if (url.endsWith(`/api/v1/matches/${match.id}`)) {
          return jsonResponse(match);
        }
        if (url.endsWith(`/api/v1/jobs/${job.id}/matches`)) {
          return jsonResponse({ items: [match], total: 1, job_id: job.id });
        }
        if (url.includes("/api/v1/documents")) {
          return jsonResponse({ items: [], total: 0, skip: 0, limit: 50 });
        }
        return jsonResponse({ detail: { message: `Unhandled ${url}` } }, 500);
      }),
    );

    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Ranked dashboard" }));
    expect(await screen.findByRole("heading", { name: "Ranked dashboard" })).toBeInTheDocument();
    expect(screen.getByTestId("score-disclaimer").textContent).toMatch(/not a probability/i);
    expect(screen.queryByText(/hiring probability/i)).not.toBeInTheDocument();

    await user.click(await screen.findByRole("button", { name: /Junior Data Engineer/i }));
    expect(await screen.findByTestId("score-breakdown")).toBeInTheDocument();
    expect(screen.getByTestId("score-breakdown")).toHaveTextContent("Technical skills");
    expect(screen.getByText("Job salary is unknown.")).toBeInTheDocument();
    expect(screen.getByText(/skill: Python/)).toBeInTheDocument();
    expect(screen.getByText("Match history")).toBeInTheDocument();
  });
});

describe("Document review", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows a generated draft with an unsupported claim flagged and does not submit", async () => {
    const user = userEvent.setup();
    const draft = {
      id: "77777777-7777-7777-7777-777777777777",
      candidate_id: "44444444-4444-4444-4444-444444444444",
      job_id: job.id,
      family_id: "88888888-8888-8888-8888-888888888888",
      document_type: "cover_letter",
      title: "Cover letter draft for Junior Data Engineer",
      mime_type: "text/plain",
      original_filename: "cover_letter-v1.txt",
      size_bytes: 120,
      version: 1,
      generated_by_ai: true,
      approval_status: "draft",
      generation_run_id: "99999999-9999-9999-9999-999999999999",
      created_at: "2026-12-23T08:00:00Z",
      unsupported_claim_count: 1,
      submitted_externally: false,
      body_text:
        "I have experience with Python.\nI have experience with Kubernetes.\nThis draft is for candidate review and has not been submitted.",
      extracted_text: null,
      claims: [
        {
          id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
          document_id: "77777777-7777-7777-7777-777777777777",
          claim_text: "I have experience with Python.",
          claim_kind: "skill",
          evidence_id: null,
          evidence_ref_type: "skill",
          evidence_ref_id: "55555555-5555-5555-5555-555555555555",
          validation_status: "supported",
          created_at: "2026-12-23T08:00:00Z",
        },
        {
          id: "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
          document_id: "77777777-7777-7777-7777-777777777777",
          claim_text: "I have experience with Kubernetes.",
          claim_kind: "skill",
          evidence_id: null,
          evidence_ref_type: null,
          evidence_ref_id: null,
          validation_status: "unsupported",
          created_at: "2026-12-23T08:00:00Z",
        },
      ],
    };

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const searchResponse = stubSearchApis(url, init);
        if (searchResponse) {
          return searchResponse;
        }
        if (url.endsWith("/api/v1/auth/status")) {
          return jsonResponse({ auth_required: false, authenticated: true, username: null });
        }
        if (url.includes("/api/v1/matches?") || url.endsWith("/api/v1/matches")) {
          return jsonResponse({
            items: [],
            total: 0,
            skip: 0,
            limit: 50,
            score_disclaimer: match.score_disclaimer,
            score_is_hiring_probability: false,
          });
        }
        if (url.endsWith("/api/v1/matches/settings")) {
          return jsonResponse({
            scoring_version: "1.0",
            weights: match.weights_snapshot,
            default_weights: match.weights_snapshot,
            score_disclaimer: match.score_disclaimer,
            score_is_hiring_probability: false,
            semantic_matching: "Scoring version 1.0 is deterministic.",
          });
        }
        if (url.includes("/api/v1/jobs?") || url.endsWith("/api/v1/jobs")) {
          return jsonResponse({ items: [job], total: 1, skip: 0, limit: 50 });
        }
        if (url.includes("/api/v1/documents?") || url.endsWith("/api/v1/documents")) {
          return jsonResponse({ items: [draft], total: 1, skip: 0, limit: 50 });
        }
        if (url.endsWith("/api/v1/documents/generate") && init?.method === "POST") {
          return jsonResponse(
            {
              run_id: draft.generation_run_id,
              job_id: job.id,
              status: "queued",
              submitted_externally: false,
            },
            202,
          );
        }
        if (url.endsWith(`/api/v1/documents/generation-runs/${draft.generation_run_id}`)) {
          return jsonResponse({
            id: draft.generation_run_id,
            job_id: job.id,
            status: "succeeded",
            provider: "fixture",
            output_document_ids: [draft.id],
            submitted_externally: false,
            error_summary: null,
          });
        }
        if (url.endsWith(`/api/v1/documents/${draft.id}`)) {
          return jsonResponse(draft);
        }
        return jsonResponse({ detail: { message: `Unhandled ${url}` } }, 500);
      }),
    );

    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Document review" }));
    expect(await screen.findByRole("heading", { name: "Document review" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Generate drafts" }));
    expect(
      await screen.findByText(
        "Drafts generated for review. Preparing a draft does not submit an application or send a message.",
      ),
    ).toBeInTheDocument();
    expect(await screen.findByText("Unsupported claim flagged")).toBeInTheDocument();
    expect(screen.getByText("I have experience with Kubernetes.")).toBeInTheDocument();
    expect(screen.getByText("Supported by profile evidence")).toBeInTheDocument();
    expect(screen.queryByText(/application submitted/i)).not.toBeInTheDocument();
  });
});

describe("Application pipeline", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("creates an application from a shortlisted job and records a timeline event", async () => {
    const user = userEvent.setup();
    const shortlisted = { ...job, status: "shortlisted" as const };
    const application = {
      id: "12121212-1212-1212-1212-121212121212",
      job_id: job.id,
      candidate_id: "44444444-4444-4444-4444-444444444444",
      status: "shortlisted",
      applied_at: null,
      next_follow_up_at: null,
      last_activity_at: "2026-12-23T08:00:00Z",
      notes: null,
      submitted_externally: false,
      created_at: "2026-12-23T08:00:00Z",
      updated_at: "2026-12-23T08:00:00Z",
      title: job.title,
      company_name: job.company_name,
      job_status: "shortlisted",
      allowed_next_statuses: ["preparing", "withdrawn", "archived"],
      pipeline_disclaimer:
        "Pipeline status is separate from execution. A candidate-recorded applied status is not portal confirmation.",
    };
    const events = [
      {
        id: "13131313-1313-1313-1313-131313131313",
        application_id: application.id,
        event_type: "created",
        description: "Application created from a shortlisted job. Nothing was submitted.",
        event_at: "2026-12-23T08:00:00Z",
        metadata: {},
        created_at: "2026-12-23T08:00:00Z",
      },
    ];
    let created = false;

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const searchResponse = stubSearchApis(url, init);
        if (searchResponse) {
          return searchResponse;
        }
        if (url.endsWith("/api/v1/auth/status")) {
          return jsonResponse({ auth_required: false, authenticated: true, username: null });
        }
        if (url.includes("/api/v1/matches?") || url.endsWith("/api/v1/matches")) {
          return jsonResponse({
            items: [],
            total: 0,
            skip: 0,
            limit: 50,
            score_disclaimer: match.score_disclaimer,
            score_is_hiring_probability: false,
          });
        }
        if (url.endsWith("/api/v1/matches/settings")) {
          return jsonResponse({
            scoring_version: "1.0",
            weights: match.weights_snapshot,
            default_weights: match.weights_snapshot,
            score_disclaimer: match.score_disclaimer,
            score_is_hiring_probability: false,
            semantic_matching: "Scoring version 1.0 is deterministic.",
          });
        }
        if (url.includes("/api/v1/jobs?") || url.endsWith("/api/v1/jobs")) {
          return jsonResponse({ items: [shortlisted], total: 1, skip: 0, limit: 50 });
        }
        if (url.includes("/api/v1/applications?") || url.endsWith("/api/v1/applications")) {
          if (init?.method === "POST") {
            created = true;
            return jsonResponse(application, 201);
          }
          return jsonResponse({
            items: created ? [application] : [],
            total: created ? 1 : 0,
            skip: 0,
            limit: 50,
          });
        }
        if (url.endsWith("/api/v1/applications") && init?.method === "POST") {
          created = true;
          return jsonResponse(application, 201);
        }
        if (url.endsWith(`/api/v1/applications/${application.id}`)) {
          return jsonResponse(application);
        }
        if (url.endsWith(`/api/v1/applications/${application.id}/events`) && init?.method === "POST") {
          events.push({
            id: "14141414-1414-1414-1414-141414141414",
            application_id: application.id,
            event_type: "recruiter_reply",
            description: "Recruiter asked for availability next week.",
            event_at: "2026-12-23T09:00:00Z",
            metadata: {},
            created_at: "2026-12-23T09:00:00Z",
          });
          return jsonResponse(events[events.length - 1], 201);
        }
        if (url.endsWith(`/api/v1/applications/${application.id}/events`)) {
          return jsonResponse({ items: events, total: events.length });
        }
        if (url.endsWith(`/api/v1/applications/${application.id}/interview-prep`)) {
          return jsonResponse({ detail: { message: "No interview preparation pack exists." } }, 404);
        }
        if (url.includes("/api/v1/notifications")) {
          return jsonResponse({ items: [], total: 0, skip: 0, limit: 20 });
        }
        return jsonResponse({ detail: { message: `Unhandled ${url}` } }, 500);
      }),
    );

    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Applications" }));
    expect(await screen.findByRole("heading", { name: "Application pipeline" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Create application" }));
    expect(
      await screen.findByText("Application created from the shortlisted job. Nothing was submitted."),
    ).toBeInTheDocument();
    await user.type(
      screen.getByLabelText("Event description"),
      "Recruiter asked for availability next week.",
    );
    await user.click(screen.getByRole("button", { name: "Add timeline event" }));
    expect(await screen.findByText("Timeline event recorded.")).toBeInTheDocument();
    expect(screen.getByText("Recruiter asked for availability next week.")).toBeInTheDocument();
    expect(screen.queryByText(/application submitted/i)).not.toBeInTheDocument();
  });
});

describe("Weekly report", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows pipeline metrics without treating scores as hiring probability", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const searchResponse = stubSearchApis(url, init);
        if (searchResponse) {
          return searchResponse;
        }
        if (url.endsWith("/api/v1/auth/status")) {
          return jsonResponse({ auth_required: false, authenticated: true, username: null });
        }
        if (url.includes("/api/v1/matches?") || url.endsWith("/api/v1/matches")) {
          return jsonResponse({
            items: [],
            total: 0,
            skip: 0,
            limit: 50,
            score_disclaimer: match.score_disclaimer,
            score_is_hiring_probability: false,
          });
        }
        if (url.endsWith("/api/v1/matches/settings")) {
          return jsonResponse({
            scoring_version: "1.0",
            weights: match.weights_snapshot,
            default_weights: match.weights_snapshot,
            score_disclaimer: match.score_disclaimer,
            score_is_hiring_probability: false,
            semantic_matching: "Scoring version 1.0 is deterministic.",
          });
        }
        if (url.endsWith("/api/v1/analytics/weekly")) {
          return jsonResponse({
            id: "15151515-1515-1515-1515-151515151515",
            week_start: "2026-12-21",
            trigger_type: "on_demand",
            generated_at: "2026-12-23T08:00:00Z",
            score_is_hiring_probability: false,
            submitted_externally: false,
            payload: {
              week_start: "2026-12-21",
              week_end: "2026-12-27",
              jobs_discovered: 2,
              jobs_shortlisted: 1,
              current_matches: 1,
              match_score_distribution: { unknown: 0, below_50: 0, "50_to_74": 0, "75_plus": 1 },
              applications_total: 1,
              applications_created: 1,
              applications_by_status: { shortlisted: 1 },
              applications_applied_or_later: 0,
              outcomes: { rejected: 0, offer: 0, withdrawn: 0, interview: 0 },
              follow_ups_due: 0,
              follow_ups_upcoming: 0,
              observed_skill_demand: [{ name: "Python", count: 1 }],
              score_disclaimer:
                "Match scores are a prioritization aid. They are not a probability of interview, hiring, or success.",
              score_is_hiring_probability: false,
              submitted_externally: false,
              learning_loop_note: "Observed signals can inform later search suggestions.",
            },
          });
        }
        return jsonResponse({ detail: { message: `Unhandled ${url}` } }, 500);
      }),
    );

    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Weekly report" }));
    expect(await screen.findByRole("heading", { name: "Weekly report" })).toBeInTheDocument();
    expect(screen.getByText("Jobs discovered")).toBeInTheDocument();
    expect(screen.getByText("Python: 1")).toBeInTheDocument();
    expect(
      screen.getByText(
        "Match scores are a prioritization aid. They are not a probability of interview, hiring, or success.",
      ),
    ).toBeInTheDocument();
  });
});

describe("Sign-in", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows the sign-in page before the workspace opens", async () => {
    const user = userEvent.setup();
    let signedIn = false;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const searchResponse = stubSearchApis(url, init);
        if (searchResponse) {
          return searchResponse;
        }
        if (url.endsWith("/api/v1/auth/status")) {
          return jsonResponse({
            auth_required: true,
            authenticated: signedIn,
            username: signedIn ? "owner" : null,
          });
        }
        if (url.endsWith("/api/v1/auth/login") && init?.method === "POST") {
          signedIn = true;
          return jsonResponse({ auth_required: true, authenticated: true, username: "owner" });
        }
        if (url.includes("/api/v1/matches?") || url.endsWith("/api/v1/matches")) {
          return jsonResponse({
            items: [],
            total: 0,
            skip: 0,
            limit: 50,
            score_disclaimer: match.score_disclaimer,
            score_is_hiring_probability: false,
          });
        }
        if (url.endsWith("/api/v1/matches/settings")) {
          return jsonResponse({
            scoring_version: "1.0",
            weights: match.weights_snapshot,
            default_weights: match.weights_snapshot,
            score_disclaimer: match.score_disclaimer,
            score_is_hiring_probability: false,
            semantic_matching: "Scoring version 1.0 is deterministic.",
          });
        }
        return jsonResponse({ detail: { message: `Unhandled ${url}` } }, 500);
      }),
    );

    render(<App />);
    expect(await screen.findByRole("heading", { name: "Sign in to JobPilot" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Search" })).not.toBeInTheDocument();

    await user.type(screen.getByLabelText("Username"), "owner");
    await user.type(screen.getByLabelText("Password"), "correct-horse");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("heading", { name: "Search" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign out" })).toBeInTheDocument();
  });
});

describe("Search", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("runs one search and shows ranked results, a match explanation, and a market report", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const searchResponse = stubSearchApis(url, init);
        if (searchResponse) {
          return searchResponse;
        }
        if (url.endsWith("/api/v1/auth/status")) {
          return jsonResponse({ auth_required: false, authenticated: true, username: null });
        }
        if (url.endsWith(`/api/v1/matches/${match.id}`)) {
          return jsonResponse(match);
        }
        return jsonResponse({ detail: { message: `Unhandled ${url}` } }, 500);
      }),
    );

    render(<App />);
    expect(await screen.findByRole("heading", { name: "Search" })).toBeInTheDocument();
    const searchButtons = screen.getAllByRole("button", { name: "Search" });
    await user.click(searchButtons[searchButtons.length - 1]);
    expect((await screen.findAllByText("Junior AI Engineer")).length).toBeGreaterThan(0);
    expect(await screen.findByText("Required skill Python is a exact match.")).toBeInTheDocument();
    expect(screen.getByTestId("market-report")).toBeInTheDocument();
    expect(screen.getByText(/Sources queried 1/)).toBeInTheDocument();
    expect(screen.getByText("Analyzed listings: 1")).toBeInTheDocument();
    expect(screen.getByText("python: 1")).toBeInTheDocument();
    expect(screen.queryByText(/"result_count"/)).not.toBeInTheDocument();
    expect(screen.getByText("estimate: No salaries were listed in this result set.")).toBeInTheDocument();
    expect(screen.getByTestId("search-score-disclaimer").textContent).toMatch(/not a probability/i);
  });
});

describe("Profile", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("keeps extracted CV facts unverified until the candidate confirms them", async () => {
    const user = userEvent.setup();
    let verified = false;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const searchResponse = stubSearchApis(url, init);
        if (searchResponse) {
          return searchResponse;
        }
        if (url.endsWith("/api/v1/auth/status")) {
          return jsonResponse({ auth_required: false, authenticated: true, username: null });
        }
        if (url.endsWith("/api/v1/profile") && (!init?.method || init.method === "GET")) {
          return jsonResponse({
            id: "44444444-4444-4444-4444-444444444444",
            full_name: verified ? "Alex Candidate" : null,
            email: null,
            phone: null,
            location: verified ? "Paris" : null,
            professional_summary: null,
            preferences: {
              target_roles: [],
              target_countries: [],
              contract_types: [],
              work_arrangements: [],
              seniority_levels: [],
              languages: [],
            },
            skills: verified ? [{ id: "55555555-5555-5555-5555-555555555555", name: "Python" }] : [],
          });
        }
        if (url.endsWith("/api/v1/documents/upload") && init?.method === "POST") {
          return jsonResponse({
            id: "77777777-7777-7777-7777-777777777777",
            document_type: "base_cv",
          });
        }
        if (url.endsWith("/api/v1/profile/cv/77777777-7777-7777-7777-777777777777/extract")) {
          return jsonResponse({
            id: "88888888-8888-8888-8888-888888888888",
            document_id: "77777777-7777-7777-7777-777777777777",
            status: "succeeded",
            extracted_facts: { full_name: "Alex Candidate", location: "Paris", skills: ["Python"] },
            verified: false,
            authoritative: false,
            error_summary: null,
          });
        }
        if (url.endsWith("/api/v1/profile/cv/extractions/88888888-8888-8888-8888-888888888888/verify")) {
          verified = true;
          return jsonResponse({
            id: "88888888-8888-8888-8888-888888888888",
            document_id: "77777777-7777-7777-7777-777777777777",
            status: "succeeded",
            extracted_facts: { full_name: "Alex Candidate", location: "Paris", skills: ["Python"] },
            verified: true,
            authoritative: true,
            error_summary: null,
          });
        }
        return jsonResponse({ detail: { message: `Unhandled ${url}` } }, 500);
      }),
    );

    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Profile" }));
    expect(await screen.findByRole("heading", { name: "Profile" })).toBeInTheDocument();
    const file = new File(["Name: Alex Candidate\nLocation: Paris\nSkills: Python"], "cv.txt", {
      type: "text/plain",
    });
    await user.upload(screen.getByLabelText("Master CV file"), file);
    await user.click(screen.getByRole("button", { name: "Upload and extract" }));
    expect(await screen.findByText(/Authoritative: no/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Verify extracted facts" }));
    expect(await screen.findByText(/Authoritative: yes/)).toBeInTheDocument();
  });

  it("does not present an empty CV extraction as success", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const searchResponse = stubSearchApis(url, init);
        if (searchResponse) {
          return searchResponse;
        }
        if (url.endsWith("/api/v1/auth/status")) {
          return jsonResponse({ auth_required: false, authenticated: true, username: null });
        }
        if (url.endsWith("/api/v1/profile") && (!init?.method || init.method === "GET")) {
          return jsonResponse({
            id: "44444444-4444-4444-4444-444444444444",
            full_name: null,
            email: null,
            phone: null,
            location: null,
            professional_summary: null,
            preferences: {
              target_roles: [],
              target_countries: [],
              contract_types: [],
              work_arrangements: [],
              seniority_levels: [],
              languages: [],
            },
            skills: [],
            experience: [],
            education: [],
          });
        }
        if (url.endsWith("/api/v1/documents/upload") && init?.method === "POST") {
          return jsonResponse({
            id: "77777777-7777-7777-7777-777777777777",
            document_type: "base_cv",
          });
        }
        if (url.endsWith("/api/v1/profile/cv/77777777-7777-7777-7777-777777777777/extract")) {
          return jsonResponse({
            id: "88888888-8888-8888-8888-888888888888",
            document_id: "77777777-7777-7777-7777-777777777777",
            status: "empty",
            extracted_facts: { full_name: null, skills: [], experience: [], education: [] },
            verified: false,
            authoritative: false,
            error_summary: "No candidate facts were extracted from the CV.",
          });
        }
        return jsonResponse({ detail: { message: `Unhandled ${url}` } }, 500);
      }),
    );

    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Profile" }));
    const file = new File(["Camille Martin\nCompétences\nPython"], "cv.txt", {
      type: "text/plain",
    });
    await user.upload(screen.getByLabelText("Master CV file"), file);
    await user.click(screen.getByRole("button", { name: "Upload and extract" }));
    expect(await screen.findByText(/not a successful extraction/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Verify extracted facts" })).not.toBeInTheDocument();
    expect(screen.queryByText(/CV facts extracted/i)).not.toBeInTheDocument();
  });
});

describe("Application preparation", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("opens the workspace from job explorer and lists missing salary and start date", async () => {
    const user = userEvent.setup();
    const preparationId = "99999999-9999-9999-9999-999999999999";
    const runId = "88888888-8888-8888-8888-888888888888";
    const workspace = {
      id: preparationId,
      candidate_id: "44444444-4444-4444-4444-444444444444",
      job_id: job.id,
      application_id: null,
      status: "draft",
      current_version: 1,
      profile_snapshot_hash: "profile",
      job_snapshot_hash: "job",
      submitted_externally: false,
      allowed_next_statuses: ["preparing", "ready_for_review"],
      disclaimer:
        "JobPilot prepares drafts for candidate review. It does not submit applications or send messages.",
      job: {
        id: job.id,
        title: "Data Engineer",
        company_name: "Hexa Pipeline Fixture",
        location_text: "France, hybrid",
        original_description:
          "SYNTHETIC EVALUATION FIXTURE — not a real job opportunity. This listing exists only for controlled evaluation.",
        status: "new",
      },
      analysis: {
        fixture_label:
          "SYNTHETIC EVALUATION FIXTURE — not a real job opportunity. This listing exists only for controlled evaluation.",
        gaps: ["Spark"],
        supported_requirements: ["Python", "SQL"],
      },
      questions: [
        {
          question_key: "salary_expectation",
          question_text: "Salary expectation",
          status: "needs_user_input",
          answer_text: null,
          source_evidence_ref: null,
        },
        {
          question_key: "start_date",
          question_text: "Start date or availability",
          status: "needs_user_input",
          answer_text: null,
          source_evidence_ref: null,
        },
      ],
      tailored_cv: {
        id: "aaaaaaa1-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        document_type: "tailored_cv",
        title: "Tailored CV for Data Engineer",
        version: 1,
        mime_type: "application/pdf",
        body_text: "Lea Martin\nSkills\nPython, SQL, PostgreSQL, Git, Airflow",
        approval_status: "draft",
        unsupported_claim_count: 0,
      },
      cover_letter: {
        id: "aaaaaaa2-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        document_type: "cover_letter",
        title: "Cover letter for Data Engineer",
        version: 1,
        mime_type: "application/pdf",
        body_text: "Verified skills: Python, SQL. This draft is for candidate review and has not been submitted.",
        approval_status: "draft",
        unsupported_claim_count: 0,
      },
      claims: [{ claim_text: "Skill: Python", claim_kind: "skill", validation_status: "supported" }],
      versions: [1],
      created_at: "2026-12-30T08:00:00Z",
      updated_at: "2026-12-30T08:00:00Z",
    };

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith("/api/v1/auth/status")) {
          return jsonResponse({ auth_required: false, authenticated: true, username: null });
        }
        if (url.includes("/api/v1/jobs?") || url.endsWith("/api/v1/jobs")) {
          return jsonResponse({ items: [job], total: 1, skip: 0, limit: 50 });
        }
        if (url.endsWith(`/api/v1/jobs/${job.id}`) && (!init?.method || init.method === "GET")) {
          return jsonResponse(job);
        }
        if (url.endsWith(`/api/v1/jobs/${job.id}/preparations`) && init?.method === "POST") {
          return jsonResponse({ ...workspace, status: "not_started", current_version: 0, tailored_cv: null, cover_letter: null, claims: [], versions: [] });
        }
        if (url.endsWith(`/api/v1/preparations/${preparationId}/generate`) && init?.method === "POST") {
          return jsonResponse(
            {
              run_id: runId,
              preparation_id: preparationId,
              job_id: job.id,
              status: "queued",
              submitted_externally: false,
            },
            202,
          );
        }
        if (url.endsWith(`/api/v1/preparations/runs/${runId}`)) {
          return jsonResponse({
            id: runId,
            preparation_id: preparationId,
            status: "succeeded",
            error_code: null,
            error_summary: null,
            submitted_externally: false,
          });
        }
        if (url.endsWith(`/api/v1/preparations/${preparationId}`)) {
          return jsonResponse(workspace);
        }
        if (url.endsWith(`/api/v1/preparations/${preparationId}/compare`)) {
          return jsonResponse({
            master_cv: {
              id: "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
              title: "P1 synthetic master CV",
              version: 1,
              extracted_text: "Lea Martin\nPython, SQL",
              mime_type: "application/pdf",
              sha256: "abc",
            },
            tailored_cv: {
              id: workspace.tailored_cv.id,
              title: workspace.tailored_cv.title,
              version: 1,
              body_text: workspace.tailored_cv.body_text,
              mime_type: "application/pdf",
            },
            master_unchanged: true,
            submitted_externally: false,
          });
        }
        return jsonResponse({ detail: { message: `Unhandled ${url}` } }, 500);
      }),
    );

    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Job explorer" }));
    await user.click(await screen.findByRole("button", { name: /Junior Data Engineer/ }));
    await user.click(await screen.findByRole("button", { name: "Prepare application" }));
    expect(await screen.findByRole("heading", { name: "Application preparation" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Generate drafts" }));
    expect(await screen.findByTestId("tailored-cv")).toHaveTextContent("Lea Martin");
    expect(screen.getByTestId("tailored-cv")).toHaveTextContent(
      "Python, SQL, PostgreSQL, Git, Airflow",
    );
    expect(screen.getByTestId("cover-letter")).toHaveTextContent("has not been submitted");
    expect(screen.getByTestId("cv-compare")).toHaveTextContent("The uploaded master CV is unchanged.");
    expect(screen.getByTestId("missing-answers")).toHaveTextContent("Salary expectation");
    expect(screen.getByTestId("missing-answers")).toHaveTextContent("Start date or availability");
    expect(screen.getAllByText("Needs user input").length).toBeGreaterThanOrEqual(2);
    expect(screen.queryByRole("button", { name: /submit/i })).not.toBeInTheDocument();
  });
});

describe("Application execution", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows execution policy, missing work authorization, and submitted confirmation", async () => {
    const user = userEvent.setup();
    const preparationId = "99999999-9999-9999-9999-999999999999";
    const executionId = "77777777-7777-7777-7777-777777777777";
    const runId = "66666666-6666-6666-6666-666666666666";
    const preparation = {
      id: preparationId,
      job_id: job.id,
      status: "ready",
      current_version: 1,
      submitted_externally: false,
      allowed_next_statuses: ["preparing"],
      disclaimer: "JobPilot prepares drafts for candidate review. It does not submit applications or send messages.",
      job: {
        id: job.id,
        title: job.title,
        company_name: job.company_name,
        location_text: job.location_text,
        original_description: job.original_description,
        status: "new",
      },
      analysis: {},
      questions: [],
      tailored_cv: {
        id: "aaaaaaa1-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        document_type: "tailored_cv",
        title: "Tailored CV",
        version: 1,
        mime_type: "application/pdf",
        body_text: "Lea Martin",
        approval_status: "draft",
        unsupported_claim_count: 0,
      },
      cover_letter: null,
      claims: [],
      versions: [1],
      created_at: "2026-12-30T08:00:00Z",
      updated_at: "2026-12-30T08:00:00Z",
    };
    let executionStatus = "awaiting_user";
    const executionPayload = () => ({
      id: executionId,
      job_id: job.id,
      preparation_id: preparationId,
      preparation_version: 1,
      application_id: null,
      adapter_key: "synthetic_local",
      destination_url: "http://127.0.0.1:8000/synthetic-portal/jobs/j11/apply",
      status: executionStatus,
      authorization_mode: null,
      authorized_at: executionStatus === "submitted" ? "2026-12-30T09:00:00Z" : null,
      policy: { mode: "authorized_automation", paused: false, disabled: false },
      disclaimer: "Execution can fill and submit only on the synthetic local portal after explicit authorization.",
      synthetic_portal: true,
      job: { id: job.id, title: job.title, company_name: job.company_name, canonical_url: null },
      preparation_status: "ready",
      tailored_cv: { id: "aaaaaaa1-aaaa-aaaa-aaaa-aaaaaaaaaaaa", title: "Tailored CV", version: 1, original_filename: "tailored_cv-v1.pdf" },
      cover_letter: null,
      form: {},
      challenge_kind: executionStatus === "blocked_challenge" ? "captcha" : null,
      mappings: [],
      unresolved_fields:
        executionStatus === "awaiting_user"
          ? [{ field_key: "work_authorization", field_label: "Work authorization", status: "unresolved", source_kind: null, source_ref: null, value_present: false, required: true, mapped_value: null }]
          : [],
      evidence:
        executionStatus === "submitted"
          ? [{ id: "ev1", kind: "confirmation", confirmation_id: "abc123", final_url: "http://127.0.0.1/confirmation/abc123", reliable: true, has_screenshot: false, created_at: "2026-12-30T09:00:00Z" }]
          : [],
      created_at: "2026-12-30T08:00:00Z",
      updated_at: "2026-12-30T08:00:00Z",
    });

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith("/api/v1/auth/status")) {
          return jsonResponse({ auth_required: false, authenticated: true, username: null });
        }
        if (url.includes("/api/v1/jobs?") || url.endsWith("/api/v1/jobs")) {
          return jsonResponse({ items: [job], total: 1, skip: 0, limit: 50 });
        }
        if (url.endsWith(`/api/v1/jobs/${job.id}`)) {
          return jsonResponse(job);
        }
        if (url.endsWith(`/api/v1/jobs/${job.id}/preparations`) && init?.method === "POST") {
          return jsonResponse(preparation);
        }
        if (url.endsWith(`/api/v1/preparations/${preparationId}`)) {
          return jsonResponse(preparation);
        }
        if (url.endsWith(`/api/v1/preparations/${preparationId}/compare`)) {
          return jsonResponse({ master_cv: null, tailored_cv: null, master_unchanged: true, submitted_externally: false });
        }
        if (url.endsWith(`/api/v1/preparations/${preparationId}/executions`) && init?.method === "POST") {
          return jsonResponse(executionPayload());
        }
        if (url.endsWith("/api/v1/execution/policy") && (!init?.method || init.method === "GET")) {
          return jsonResponse({
            mode: "preparation_only",
            paused: false,
            disabled: false,
            adapters: [{ adapter_key: "synthetic_local", implemented: true, enabled: true }],
            updated_at: null,
          });
        }
        if (url.endsWith(`/api/v1/executions/${executionId}`)) {
          return jsonResponse(executionPayload());
        }
        if (url.endsWith(`/api/v1/executions/${executionId}/start`) && init?.method === "POST") {
          return jsonResponse({ run_id: runId, execution_id: executionId, job_id: job.id, status: "queued", action: "fill" }, 202);
        }
        if (url.endsWith(`/api/v1/executions/runs/${runId}`)) {
          return jsonResponse({ id: runId, execution_id: executionId, job_id: job.id, action: "fill", status: "succeeded", adapter_key: "synthetic_local", error_code: null, error_summary: null });
        }
        return jsonResponse({ detail: { message: `Unhandled ${url}` } }, 500);
      }),
    );

    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Job explorer" }));
    await user.click(await screen.findByRole("button", { name: /Junior Data Engineer/ }));
    await user.click(await screen.findByRole("button", { name: "Prepare application" }));
    expect(await screen.findByRole("button", { name: "Execute application" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Execute application" }));
    expect(await screen.findByRole("heading", { name: "Application execution" })).toBeInTheDocument();
    expect(screen.getByText(/preparation only/i)).toBeInTheDocument();
    expect(screen.getByTestId("execution-missing")).toHaveTextContent("Work authorization");
    expect(screen.getByTestId("execution-missing")).toHaveTextContent("Needs user input");
    executionStatus = "submitted";
    await user.click(screen.getByRole("button", { name: "Fill portal form" }));
    expect(await screen.findByTestId("execution-submitted")).toHaveTextContent("abc123");
  });
});

describe("JobPilot Browser", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows browser status, current site, and manual login copy", async () => {
    const user = userEvent.setup();
    let status = "stopped";
    let host: string | null = null;
    const payload = () => ({
      status,
      login_state: status === "awaiting_login" ? "awaiting_login" : "unknown",
      current_url: host ? "http://127.0.0.1:8000/synthetic-portal/jobs/j11/apply" : null,
      current_host: host,
      lock_owner: status === "stopped" ? null : "42",
      locked: status !== "stopped",
      last_error_code: null,
      last_error_summary: null,
      disclaimer: "JobPilot Browser is a dedicated persistent browser. Sign in yourself.",
      supported_platform: false,
      synthetic_portal_only: true,
      updated_at: null,
    });

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith("/api/v1/auth/status")) {
          return jsonResponse({ auth_required: false, authenticated: true, username: null });
        }
        if (url.endsWith("/api/v1/browser") && (!init?.method || init.method === "GET")) {
          return jsonResponse(payload());
        }
        if (url.endsWith("/api/v1/browser/start") && init?.method === "POST") {
          status = "ready";
          return jsonResponse(payload());
        }
        if (url.endsWith("/api/v1/browser/open") && init?.method === "POST") {
          status = "awaiting_login";
          host = "127.0.0.1";
          return jsonResponse(payload());
        }
        return jsonResponse({ detail: { message: `Unhandled ${url}` } }, 500);
      }),
    );

    render(<App />);
    await user.click(await screen.findByRole("button", { name: "JobPilot Browser" }));
    expect(await screen.findByRole("heading", { name: "JobPilot Browser" })).toBeInTheDocument();
    expect(screen.getByTestId("browser-status")).toHaveTextContent("stopped");
    expect(screen.getAllByText(/Sign in yourself/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/Real recruitment platforms are not supported/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Start browser" }));
    expect(await screen.findByTestId("browser-status")).toHaveTextContent("ready");
    await user.click(screen.getByRole("button", { name: "Open page" }));
    expect(await screen.findByTestId("browser-site")).toHaveTextContent("127.0.0.1");
    expect(screen.getByTestId("browser-login-wait")).toHaveTextContent("Sign in manually");
  });
});

