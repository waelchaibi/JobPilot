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

describe("Job explorer", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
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
    await user.click(screen.getByRole("button", { name: "Job explorer" }));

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
    await user.click(screen.getByRole("button", { name: "Job explorer" }));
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
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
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
    await user.click(screen.getByRole("button", { name: "Document review" }));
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
