import { FormEvent, useEffect, useMemo, useState } from "react";

import { dismissJob, getJob, importJob, listJobs, shortlistJob } from "../api/client";
import type { JobDetail, JobListItem, JobStatus } from "../types/job";

const STATUS_FILTERS: Array<JobStatus | "all"> = ["all", "new", "shortlisted", "dismissed"];

function displayTitle(job: JobListItem | JobDetail): string {
  return job.title || "Untitled listing";
}

export function JobExplorer({
  onPrepareApplication,
}: {
  onPrepareApplication?: (jobId: string) => void;
}) {
  const [jobs, setJobs] = useState<JobListItem[]>([]);
  const [selected, setSelected] = useState<JobDetail | null>(null);
  const [statusFilter, setStatusFilter] = useState<JobStatus | "all">("all");
  const [url, setUrl] = useState("");
  const [text, setText] = useState("");
  const [title, setTitle] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [locationText, setLocationText] = useState("");
  const [dismissReason, setDismissReason] = useState("");
  const [minimumScore, setMinimumScore] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const selectedId = selected?.id ?? null;

  async function refreshList(filter: JobStatus | "all" = statusFilter, score = minimumScore) {
    const parsed = score.trim() === "" ? undefined : Number(score);
    const page = await listJobs(filter, parsed);
    setJobs(page.items);
    return page.items;
  }

  useEffect(() => {
    refreshList(statusFilter).catch((err: unknown) => {
      setError(err instanceof Error ? err.message : "Could not load jobs.");
    });
  }, [statusFilter]);

  async function handleImport(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const payload = {
        url: url.trim() || undefined,
        text: text.trim() ? text : undefined,
        title: title.trim() || undefined,
        company_name: companyName.trim() || undefined,
        location_text: locationText.trim() || undefined,
      };
      const result = await importJob(payload);
      setMessage(
        result.created
          ? "Job imported."
          : "This job was already imported. The existing record was kept.",
      );
      setUrl("");
      setText("");
      setTitle("");
      setCompanyName("");
      setLocationText("");
      await refreshList();
      setSelected(result.job);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Import failed.");
    } finally {
      setBusy(false);
    }
  }

  async function inspectJob(jobId: string) {
    setError(null);
    try {
      setSelected(await getJob(jobId));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not load the job.");
    }
  }

  async function handleShortlist() {
    if (!selected) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const updated = await shortlistJob(selected.id);
      setSelected(updated);
      setMessage("Job shortlisted.");
      await refreshList();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not shortlist the job.");
    } finally {
      setBusy(false);
    }
  }

  async function handleDismiss() {
    if (!selected) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const updated = await dismissJob(selected.id, dismissReason.trim() || undefined);
      setSelected(updated);
      setDismissReason("");
      setMessage("Job dismissed.");
      await refreshList();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not dismiss the job.");
    } finally {
      setBusy(false);
    }
  }

  const emptyLabel = useMemo(
    () => (statusFilter === "all" ? "No jobs imported yet." : `No ${statusFilter} jobs.`),
    [statusFilter],
  );

  return (
    <div className="mx-auto flex min-h-screen max-w-6xl flex-col gap-6 px-4 py-8">
      <header className="rounded-2xl bg-slate-900 px-6 py-5 text-white">
        <p className="text-sm uppercase tracking-[0.2em] text-amber-300">JobPilot</p>
        <h1 className="mt-1 text-3xl font-semibold">Job explorer</h1>
        <p className="mt-2 max-w-2xl text-sm text-slate-300">
          Import a listing from a URL or pasted text, inspect the original description, then
          shortlist or dismiss it. Imported text is stored as untrusted source content.
        </p>
      </header>

      {message ? (
        <p className="rounded-lg bg-emerald-100 px-4 py-3 text-sm text-emerald-900" role="status">
          {message}
        </p>
      ) : null}
      {error ? (
        <p className="rounded-lg bg-rose-100 px-4 py-3 text-sm text-rose-900" role="alert">
          {error}
        </p>
      ) : null}

      <section className="rounded-2xl bg-white p-6 shadow-sm">
        <h2 className="text-lg font-semibold">Import a job</h2>
        <form className="mt-4 grid gap-3" onSubmit={handleImport}>
          <label className="grid gap-1 text-sm">
            Job URL
            <input
              className="rounded-lg border border-slate-300 px-3 py-2"
              value={url}
              onChange={(event) => setUrl(event.target.value)}
              placeholder="https://jobs.example.com/roles/123"
            />
          </label>
          <div className="grid gap-3 md:grid-cols-3">
            <label className="grid gap-1 text-sm">
              Title
              <input
                className="rounded-lg border border-slate-300 px-3 py-2"
                value={title}
                onChange={(event) => setTitle(event.target.value)}
              />
            </label>
            <label className="grid gap-1 text-sm">
              Company
              <input
                className="rounded-lg border border-slate-300 px-3 py-2"
                value={companyName}
                onChange={(event) => setCompanyName(event.target.value)}
              />
            </label>
            <label className="grid gap-1 text-sm">
              Location
              <input
                className="rounded-lg border border-slate-300 px-3 py-2"
                value={locationText}
                onChange={(event) => setLocationText(event.target.value)}
              />
            </label>
          </div>
          <label className="grid gap-1 text-sm">
            Original description
            <textarea
              className="min-h-32 rounded-lg border border-slate-300 px-3 py-2 font-mono text-sm"
              value={text}
              onChange={(event) => setText(event.target.value)}
              placeholder="Paste the original listing text. Required when the URL cannot be retrieved."
            />
          </label>
          <button
            className="w-fit rounded-lg bg-amber-500 px-4 py-2 font-medium text-slate-950 disabled:opacity-60"
            type="submit"
            disabled={busy}
          >
            Import job
          </button>
        </form>
      </section>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
        <section className="rounded-2xl bg-white p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-lg font-semibold">Imported jobs</h2>
            <div className="flex flex-wrap items-end gap-2">
              <label className="grid gap-1 text-xs">
                Minimum score
                <input
                  className="w-24 rounded-lg border border-slate-300 px-2 py-1"
                  value={minimumScore}
                  onChange={(event) => setMinimumScore(event.target.value)}
                  onBlur={() => {
                    refreshList().catch((err: unknown) => {
                      setError(err instanceof Error ? err.message : "Could not load jobs.");
                    });
                  }}
                />
              </label>
              {STATUS_FILTERS.map((filter) => (
                <button
                  key={filter}
                  type="button"
                  className={`rounded-full px-3 py-1 text-sm ${
                    statusFilter === filter ? "bg-slate-900 text-white" : "bg-slate-100"
                  }`}
                  onClick={() => setStatusFilter(filter)}
                >
                  {filter}
                </button>
              ))}
            </div>
          </div>
          <ul className="mt-4 grid gap-2">
            {jobs.length === 0 ? <li className="text-sm text-slate-500">{emptyLabel}</li> : null}
            {jobs.map((job) => (
              <li key={job.id}>
                <button
                  type="button"
                  className={`w-full rounded-xl border px-4 py-3 text-left ${
                    selectedId === job.id ? "border-amber-500 bg-amber-50" : "border-slate-200"
                  }`}
                  onClick={() => inspectJob(job.id)}
                >
                  <div className="flex items-center justify-between gap-3">
                    <span className="font-medium">{displayTitle(job)}</span>
                    <span className="text-xs uppercase tracking-wide text-slate-500">{job.status}</span>
                  </div>
                  <p className="mt-1 text-sm text-slate-600">
                    {[job.company_name, job.location_text].filter(Boolean).join(" · ") ||
                      "Details were not provided"}
                  </p>
                </button>
              </li>
            ))}
          </ul>
        </section>

        <section className="rounded-2xl bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold">Job detail</h2>
          {selected ? (
            <div className="mt-4 grid gap-4">
              <div>
                <h3 className="text-2xl font-semibold">{displayTitle(selected)}</h3>
                <p className="text-sm text-slate-600">
                  {[selected.company_name, selected.location_text, selected.country]
                    .filter(Boolean)
                    .join(" · ") || "No company or location was provided"}
                </p>
                <p className="mt-1 text-sm uppercase tracking-wide text-slate-500">
                  Status: {selected.status}
                </p>
                {selected.canonical_url ? (
                  <p className="mt-2 break-all text-sm">
                    Source URL:{" "}
                    <a className="text-sky-700 underline" href={selected.canonical_url}>
                      {selected.canonical_url}
                    </a>
                  </p>
                ) : null}
              </div>
              <div>
                <h4 className="text-sm font-semibold uppercase tracking-wide text-slate-500">
                  Original description
                </h4>
                <pre className="mt-2 max-h-80 overflow-auto whitespace-pre-wrap rounded-xl bg-slate-50 p-4 text-sm">
                  {selected.original_description}
                </pre>
              </div>
              {selected.dismiss_reason ? (
                <p className="text-sm text-slate-600">Dismiss reason: {selected.dismiss_reason}</p>
              ) : null}
              <div className="flex flex-wrap gap-3">
                {onPrepareApplication ? (
                  <button
                    type="button"
                    className="rounded-lg bg-amber-500 px-4 py-2 font-medium text-slate-950"
                    onClick={() => onPrepareApplication(selected.id)}
                  >
                    Prepare application
                  </button>
                ) : null}
                <button
                  type="button"
                  className="rounded-lg bg-emerald-600 px-4 py-2 text-white disabled:opacity-60"
                  onClick={handleShortlist}
                  disabled={busy}
                >
                  Shortlist
                </button>
                <button
                  type="button"
                  className="rounded-lg bg-slate-800 px-4 py-2 text-white disabled:opacity-60"
                  onClick={handleDismiss}
                  disabled={busy}
                >
                  Dismiss
                </button>
              </div>
              <label className="grid gap-1 text-sm">
                Optional dismiss reason
                <input
                  className="rounded-lg border border-slate-300 px-3 py-2"
                  value={dismissReason}
                  onChange={(event) => setDismissReason(event.target.value)}
                />
              </label>
            </div>
          ) : (
            <p className="mt-4 text-sm text-slate-500">Select a job to inspect the original listing.</p>
          )}
        </section>
      </div>
    </div>
  );
}
