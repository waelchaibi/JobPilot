import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "./App";
import type { JobDetail } from "./types/job";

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
    await user.type(screen.getByLabelText("Original description"), "Original pasted listing.");
    await user.click(screen.getByRole("button", { name: "Import job" }));
    expect(
      await screen.findByText("This job was already imported. The existing record was kept."),
    ).toBeInTheDocument();
  });
});
