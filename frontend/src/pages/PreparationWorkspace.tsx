import { FormEvent, useEffect, useState } from "react";

import {
  comparePreparation,
  createPreparation,
  downloadPreparationPdf,
  generatePreparation,
  getPreparation,
  getPreparationRun,
  markPreparationReady,
  patchPreparationAnswers,
  reviewPreparation,
} from "../api/client";
import type { PreparationCompare, PreparationWorkspace as Workspace } from "../types/preparation";

const TERMINAL = new Set(["succeeded", "failed"]);

async function waitForRun(runId: string) {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    const run = await getPreparationRun(runId);
    if (TERMINAL.has(run.status)) {
      if (run.status === "failed") {
        throw new Error(run.error_summary || "Preparation failed.");
      }
      if (run.submitted_externally) {
        throw new Error("Preparation reported an unsafe submission.");
      }
      return run;
    }
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  throw new Error("Preparation is still running.");
}

type Props = {
  jobId: string;
  onExecuteApplication?: (jobId: string) => void;
};

export function PreparationWorkspace({ jobId, onExecuteApplication }: Props) {
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [compare, setCompare] = useState<PreparationCompare | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function loadCompare(preparationId: string) {
    setCompare(await comparePreparation(preparationId));
  }

  useEffect(() => {
    let cancelled = false;
    setError(null);
    createPreparation(jobId)
      .then(async (created) => {
        if (cancelled) {
          return;
        }
        setWorkspace(created);
        if (created.current_version > 0) {
          await loadCompare(created.id);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Could not open preparation.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [jobId]);

  async function refresh(preparationId: string) {
    const next = await getPreparation(preparationId);
    setWorkspace(next);
    if (next.current_version > 0) {
      await loadCompare(preparationId);
    }
    return next;
  }

  async function handleGenerate() {
    if (!workspace) {
      return;
    }
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const accepted = await generatePreparation(workspace.id);
      await waitForRun(accepted.run_id);
      await refresh(workspace.id);
      setMessage("Drafts are ready for review. JobPilot does not submit applications.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not generate drafts.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveAnswers(event: FormEvent) {
    event.preventDefault();
    if (!workspace) {
      return;
    }
    const payload = workspace.questions
      .filter((item) => item.status === "needs_user_input")
      .map((item) => ({
        question_key: item.question_key,
        answer_text: (answers[item.question_key] || "").trim(),
      }))
      .filter((item) => item.answer_text);
    if (payload.length === 0) {
      setError("Enter an answer for a missing question before saving.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const saved = await patchPreparationAnswers(workspace.id, payload);
      setWorkspace(saved);
      setMessage("Answers saved on this preparation. The profile was not changed.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not save answers.");
    } finally {
      setBusy(false);
    }
  }

  async function handleReview() {
    if (!workspace) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setWorkspace(await reviewPreparation(workspace.id));
      setMessage("This version is ready for candidate review. Nothing was submitted.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not mark the draft for review.");
    } finally {
      setBusy(false);
    }
  }

  async function handleReady() {
    if (!workspace) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setWorkspace(await markPreparationReady(workspace.id));
      setMessage("Marked ready for your own later use. JobPilot did not submit the application.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not mark the preparation ready.");
    } finally {
      setBusy(false);
    }
  }

  async function handleDownload(documentId: string, filename: string) {
    if (!workspace) {
      return;
    }
    const blob = await downloadPreparationPdf(workspace.id, documentId);
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.click();
    URL.revokeObjectURL(url);
  }

  const missing = workspace?.questions.filter((item) => item.status === "needs_user_input") ?? [];

  return (
    <div className="mx-auto flex min-h-screen max-w-6xl flex-col gap-6 px-4 py-8">
      <header className="rounded-2xl bg-slate-900 px-6 py-5 text-white">
        <p className="text-sm uppercase tracking-[0.2em] text-amber-300">JobPilot</p>
        <h1 className="mt-1 text-3xl font-semibold">Application preparation</h1>
        <p className="mt-2 max-w-3xl text-sm text-slate-300">
          Draft a tailored CV, cover letter, and answers from the verified profile. JobPilot does
          not submit applications or send messages.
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

      {!workspace ? (
        <p className="text-sm text-slate-600">Opening the preparation workspace…</p>
      ) : (
        <>
          <section className="rounded-2xl bg-white p-6 shadow-sm">
            <h2 className="text-lg font-semibold">{workspace.job.title || "Untitled listing"}</h2>
            <p className="text-sm text-slate-600">
              {[workspace.job.company_name, workspace.job.location_text].filter(Boolean).join(" · ")}
            </p>
            <p className="mt-1 text-sm uppercase tracking-wide text-slate-500">
              Status: {workspace.status}
            </p>
            <p className="mt-2 text-sm text-slate-700">{workspace.disclaimer}</p>
            {workspace.analysis.fixture_label ? (
              <p className="mt-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-950">
                {workspace.analysis.fixture_label} This is not a real opportunity.
              </p>
            ) : null}
            <pre className="mt-4 max-h-48 overflow-auto whitespace-pre-wrap rounded-xl bg-slate-50 p-4 text-sm">
              {workspace.job.original_description}
            </pre>
            <div className="mt-4 flex flex-wrap gap-3">
              <button
                type="button"
                className="rounded-lg bg-amber-500 px-4 py-2 font-medium text-slate-950 disabled:opacity-60"
                onClick={() => {
                  void handleGenerate();
                }}
                disabled={busy}
              >
                Generate drafts
              </button>
              <button
                type="button"
                className="rounded-lg bg-slate-800 px-4 py-2 text-white disabled:opacity-60"
                onClick={() => {
                  void handleReview();
                }}
                disabled={busy || workspace.status !== "draft"}
              >
                Send to review
              </button>
              <button
                type="button"
                className="rounded-lg bg-emerald-700 px-4 py-2 text-white disabled:opacity-60"
                onClick={() => {
                  void handleReady();
                }}
                disabled={busy || workspace.status !== "ready_for_review"}
              >
                Mark ready
              </button>
              {workspace.status === "ready" && onExecuteApplication ? (
                <button
                  type="button"
                  className="rounded-lg bg-sky-700 px-4 py-2 text-white disabled:opacity-60"
                  onClick={() => onExecuteApplication(jobId)}
                  disabled={busy}
                >
                  Execute application
                </button>
              ) : null}
            </div>
            <p className="mt-3 text-sm text-slate-500">
              Current version {workspace.current_version}. Versions:{" "}
              {workspace.versions.join(", ") || "none yet"}.
            </p>
          </section>

          <section className="rounded-2xl bg-white p-6 shadow-sm">
            <h2 className="text-lg font-semibold">Job-specific analysis</h2>
            <p className="mt-2 text-sm text-slate-600">
              Supported: {(workspace.analysis.supported_requirements || []).join(", ") || "none yet"}
            </p>
            <p className="mt-1 text-sm text-slate-600">
              Gaps: {(workspace.analysis.gaps || []).join(", ") || "none recorded"}
            </p>
          </section>

          <section className="grid gap-6 lg:grid-cols-2">
            <article className="rounded-2xl bg-white p-6 shadow-sm" data-testid="tailored-cv">
              <h2 className="text-lg font-semibold">Tailored CV</h2>
              <pre className="mt-3 max-h-96 overflow-auto whitespace-pre-wrap rounded-xl bg-slate-50 p-4 text-sm">
                {workspace.tailored_cv?.body_text || "Generate drafts to create a tailored CV."}
              </pre>
              {workspace.tailored_cv ? (
                <button
                  type="button"
                  className="mt-3 rounded-lg bg-slate-100 px-3 py-2 text-sm"
                  onClick={() => {
                    void handleDownload(workspace.tailored_cv!.id, "tailored-cv.pdf");
                  }}
                >
                  Download tailored CV PDF
                </button>
              ) : null}
            </article>
            <article className="rounded-2xl bg-white p-6 shadow-sm" data-testid="cover-letter">
              <h2 className="text-lg font-semibold">Cover letter</h2>
              <pre className="mt-3 max-h-96 overflow-auto whitespace-pre-wrap rounded-xl bg-slate-50 p-4 text-sm">
                {workspace.cover_letter?.body_text || "Generate drafts to create a cover letter."}
              </pre>
              {workspace.cover_letter ? (
                <button
                  type="button"
                  className="mt-3 rounded-lg bg-slate-100 px-3 py-2 text-sm"
                  onClick={() => {
                    void handleDownload(workspace.cover_letter!.id, "cover-letter.pdf");
                  }}
                >
                  Download cover letter PDF
                </button>
              ) : null}
            </article>
          </section>

          <section className="rounded-2xl bg-white p-6 shadow-sm" data-testid="cv-compare">
            <h2 className="text-lg font-semibold">Master CV and tailored CV</h2>
            <p className="mt-2 text-sm text-slate-600">
              {compare?.master_unchanged
                ? "The uploaded master CV is unchanged."
                : "Master CV comparison is available after a draft exists."}
            </p>
            <div className="mt-4 grid gap-4 lg:grid-cols-2">
              <div>
                <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500">
                  Master CV
                </h3>
                <pre className="mt-2 max-h-80 overflow-auto whitespace-pre-wrap rounded-xl bg-slate-50 p-4 text-sm">
                  {compare?.master_cv?.extracted_text || "No master CV uploaded."}
                </pre>
              </div>
              <div>
                <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500">
                  Tailored CV
                </h3>
                <pre className="mt-2 max-h-80 overflow-auto whitespace-pre-wrap rounded-xl bg-slate-50 p-4 text-sm">
                  {compare?.tailored_cv?.body_text ||
                    workspace.tailored_cv?.body_text ||
                    "No tailored CV yet."}
                </pre>
              </div>
            </div>
          </section>

          <section className="rounded-2xl bg-white p-6 shadow-sm">
            <h2 className="text-lg font-semibold">Claims</h2>
            {workspace.claims.length === 0 ? (
              <p className="mt-2 text-sm text-slate-500">No claims yet.</p>
            ) : (
              <ul className="mt-3 grid gap-2 text-sm">
                {workspace.claims.map((claim) => (
                  <li key={`${claim.claim_kind}-${claim.claim_text}`}>
                    {claim.claim_text} · {claim.validation_status}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="rounded-2xl bg-white p-6 shadow-sm" data-testid="missing-answers">
            <h2 className="text-lg font-semibold">Application questions</h2>
            <p className="mt-2 text-sm text-slate-600">
              Missing salary expectation or start date stay listed as needing user input. Answers
              stay on this preparation and do not update the profile.
            </p>
            <ul className="mt-3 grid gap-3">
              {workspace.questions.map((question) => (
                <li key={question.question_key} className="rounded-xl bg-slate-50 p-3 text-sm">
                  <p className="font-medium">{question.question_text}</p>
                  <p className="text-slate-600">
                    {question.status === "needs_user_input"
                      ? "Needs user input"
                      : question.answer_text || question.status}
                  </p>
                </li>
              ))}
            </ul>
            {missing.length > 0 && workspace.current_version > 0 ? (
              <form className="mt-4 grid gap-3" onSubmit={handleSaveAnswers}>
                {missing.map((question) => (
                  <label key={question.question_key} className="grid gap-1 text-sm">
                    {question.question_text}
                    <input
                      className="rounded-lg border border-slate-300 px-3 py-2"
                      value={answers[question.question_key] || ""}
                      onChange={(event) =>
                        setAnswers((current) => ({
                          ...current,
                          [question.question_key]: event.target.value,
                        }))
                      }
                    />
                  </label>
                ))}
                <button
                  type="submit"
                  className="w-fit rounded-lg bg-slate-800 px-4 py-2 text-white disabled:opacity-60"
                  disabled={busy}
                >
                  Save answers
                </button>
              </form>
            ) : null}
          </section>
        </>
      )}
    </div>
  );
}
