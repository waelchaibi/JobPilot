import { FormEvent, useEffect, useState } from "react";

import {
  approveDocument,
  generateDocuments,
  getDocument,
  getGenerationRun,
  listDocuments,
  listJobs,
  rejectDocument,
  uploadDocument,
} from "../api/client";
import type { DocumentDetail, DocumentListItem } from "../types/document";
import type { JobListItem } from "../types/job";

async function waitForGeneration(runId: string): Promise<void> {
  for (let attempt = 0; attempt < 30; attempt += 1) {
    const run = await getGenerationRun(runId);
    if (run.status === "succeeded" || run.status === "failed") {
      if (run.status === "failed") {
        throw new Error(run.error_summary || "Draft generation failed.");
      }
      if (run.submitted_externally) {
        throw new Error("Generation reported an external submission, which is not allowed.");
      }
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 150));
  }
  throw new Error("Draft generation is still running.");
}

export function DocumentReview() {
  const [jobs, setJobs] = useState<JobListItem[]>([]);
  const [jobId, setJobId] = useState("");
  const [documents, setDocuments] = useState<DocumentListItem[]>([]);
  const [selected, setSelected] = useState<DocumentDetail | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [acknowledge, setAcknowledge] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function refreshDocuments(selectedJobId = jobId) {
    const page = await listDocuments(selectedJobId || undefined);
    setDocuments(page.items);
    return page.items;
  }

  useEffect(() => {
    Promise.all([listJobs("all"), listDocuments()])
      .then(([jobPage, documentPage]) => {
        setJobs(jobPage.items);
        setDocuments(documentPage.items);
        if (jobPage.items[0]) {
          setJobId(jobPage.items[0].id);
        }
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Could not load documents.");
      });
  }, []);

  async function inspect(documentId: string) {
    setError(null);
    const detail = await getDocument(documentId);
    setSelected(detail);
    setAcknowledge(false);
  }

  async function handleUpload(event: FormEvent) {
    event.preventDefault();
    if (!file) {
      setError("Choose a PDF, text, or Markdown file.");
      return;
    }
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const uploaded = await uploadDocument(file);
      await refreshDocuments();
      setSelected(uploaded);
      setMessage("Document stored privately. Uploaded files are treated as untrusted data.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not upload the document.");
    } finally {
      setBusy(false);
    }
  }

  async function handleGenerate() {
    if (!jobId) {
      setError("Select a job before generating drafts.");
      return;
    }
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const accepted = await generateDocuments(jobId);
      await waitForGeneration(accepted.run_id);
      const items = await refreshDocuments(jobId);
      const draft = items.find((item) => item.generated_by_ai && item.approval_status === "draft");
      if (draft) {
        await inspect(draft.id);
      }
      setMessage(
        "Drafts generated for review. Preparing a draft does not submit an application or send a message.",
      );
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not generate drafts.");
    } finally {
      setBusy(false);
    }
  }

  async function handleApprove() {
    if (!selected) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const approved = await approveDocument(selected.id, acknowledge);
      setSelected(approved);
      await refreshDocuments();
      setMessage("Draft approved for the candidate. No application was submitted.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not approve the draft.");
    } finally {
      setBusy(false);
    }
  }

  async function handleReject() {
    if (!selected) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const rejected = await rejectDocument(selected.id);
      setSelected(rejected);
      await refreshDocuments();
      setMessage("Draft rejected. No application was submitted.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not reject the draft.");
    } finally {
      setBusy(false);
    }
  }

  const unsupported =
    selected?.claims.filter((claim) => claim.validation_status === "unsupported") ?? [];

  return (
    <main className="mx-auto grid max-w-6xl gap-6 px-4 py-6 lg:grid-cols-[320px_1fr]">
      <section className="space-y-4">
        <h1 className="text-2xl font-semibold">Document review</h1>
        <p className="text-sm text-slate-600">
          Generated CVs and cover letters stay drafts until you approve them. Approval does not
          submit an application.
        </p>
        <form className="space-y-2 rounded-xl bg-white p-4 shadow-sm" onSubmit={handleUpload}>
          <label className="block text-sm font-medium" htmlFor="document-file">
            Upload CV or notes
          </label>
          <input
            id="document-file"
            type="file"
            accept=".pdf,.txt,.md,text/plain,application/pdf"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          />
          <button
            type="submit"
            disabled={busy}
            className="rounded-full bg-slate-900 px-4 py-2 text-sm text-white disabled:opacity-50"
          >
            Upload document
          </button>
        </form>
        <div className="space-y-2 rounded-xl bg-white p-4 shadow-sm">
          <label className="block text-sm font-medium" htmlFor="job-select">
            Job
          </label>
          <select
            id="job-select"
            className="w-full rounded border border-slate-300 px-3 py-2"
            value={jobId}
            onChange={(event) => {
              const next = event.target.value;
              setJobId(next);
              refreshDocuments(next).catch((err: unknown) => {
                setError(err instanceof Error ? err.message : "Could not load documents.");
              });
            }}
          >
            <option value="">Select a job</option>
            {jobs.map((job) => (
              <option key={job.id} value={job.id}>
                {job.title || "Untitled listing"}
              </option>
            ))}
          </select>
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              handleGenerate().catch(() => undefined);
            }}
            className="rounded-full bg-slate-900 px-4 py-2 text-sm text-white disabled:opacity-50"
          >
            Generate drafts
          </button>
        </div>
        <ul className="space-y-2">
          {documents.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                className="w-full rounded-xl bg-white p-3 text-left shadow-sm"
                onClick={() => {
                  inspect(item.id).catch((err: unknown) => {
                    setError(err instanceof Error ? err.message : "Could not load the document.");
                  });
                }}
              >
                <div className="font-medium">{item.title}</div>
                <div className="text-sm text-slate-600">
                  {item.document_type} · v{item.version} · {item.approval_status}
                </div>
                {item.unsupported_claim_count > 0 ? (
                  <div className="text-sm text-amber-700">
                    {item.unsupported_claim_count} unsupported claim
                    {item.unsupported_claim_count === 1 ? "" : "s"} flagged
                  </div>
                ) : null}
              </button>
            </li>
          ))}
        </ul>
      </section>
      <section className="space-y-4">
        {message ? <p className="rounded-xl bg-emerald-50 p-3 text-sm text-emerald-800">{message}</p> : null}
        {error ? <p className="rounded-xl bg-rose-50 p-3 text-sm text-rose-800">{error}</p> : null}
        {selected ? (
          <article className="space-y-4 rounded-xl bg-white p-5 shadow-sm">
            <header>
              <h2 className="text-xl font-semibold">{selected.title}</h2>
              <p className="text-sm text-slate-600">
                Version {selected.version} · {selected.approval_status}
                {selected.generated_by_ai ? " · generated draft" : " · uploaded file"}
              </p>
            </header>
            <pre className="whitespace-pre-wrap rounded-lg bg-slate-50 p-4 text-sm">
              {selected.body_text || selected.extracted_text || "No text preview is available."}
            </pre>
            {selected.generated_by_ai ? (
              <div>
                <h3 className="font-medium">Claim checks</h3>
                <ul className="mt-2 space-y-2">
                  {selected.claims.map((claim) => (
                    <li
                      key={claim.id}
                      className={`rounded-lg p-3 text-sm ${
                        claim.validation_status === "unsupported"
                          ? "bg-amber-50 text-amber-900"
                          : "bg-emerald-50 text-emerald-900"
                      }`}
                    >
                      <div className="font-medium">
                        {claim.validation_status === "unsupported"
                          ? "Unsupported claim flagged"
                          : "Supported by profile evidence"}
                      </div>
                      <div>{claim.claim_text}</div>
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <p className="text-sm text-slate-600">
                Uploaded documents are untrusted and are not treated as verified profile evidence.
              </p>
            )}
            {selected.generated_by_ai && selected.approval_status === "draft" ? (
              <div className="space-y-3">
                {unsupported.length > 0 ? (
                  <label className="flex items-start gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={acknowledge}
                      onChange={(event) => setAcknowledge(event.target.checked)}
                    />
                    I reviewed the flagged unsupported claims. Approving still does not submit an
                    application.
                  </label>
                ) : null}
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => {
                      handleApprove().catch(() => undefined);
                    }}
                    className="rounded-full bg-slate-900 px-4 py-2 text-sm text-white disabled:opacity-50"
                  >
                    Approve draft
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => {
                      handleReject().catch(() => undefined);
                    }}
                    className="rounded-full bg-slate-100 px-4 py-2 text-sm disabled:opacity-50"
                  >
                    Reject draft
                  </button>
                </div>
              </div>
            ) : null}
          </article>
        ) : (
          <p className="rounded-xl bg-white p-5 text-sm text-slate-600 shadow-sm">
            Select a document to review claims, versions, and approval status.
          </p>
        )}
      </section>
    </main>
  );
}
