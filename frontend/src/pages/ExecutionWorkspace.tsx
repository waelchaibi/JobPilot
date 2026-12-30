import { FormEvent, useEffect, useState } from "react";

import {
  authorizeExecution,
  cancelExecution,
  createExecution,
  createPreparation,
  executionScreenshotUrl,
  getExecution,
  getExecutionPolicy,
  getExecutionRun,
  getPreparation,
  pauseExecution,
  resumeExecution,
  saveExecutionAnswers,
  startExecution,
  submitExecution,
  updateExecutionPolicy,
} from "../api/client";
import type { ExecutionWorkspace as Workspace } from "../types/execution";

const TERMINAL = new Set(["succeeded", "failed"]);

async function waitForRun(runId: string) {
  for (let attempt = 0; attempt < 120; attempt += 1) {
    const run = await getExecutionRun(runId);
    if (TERMINAL.has(run.status)) {
      if (run.status === "failed") {
        throw new Error(run.error_summary || "Execution failed.");
      }
      return run;
    }
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  throw new Error("Execution is still running.");
}

type Props = {
  jobId: string;
};

export function ExecutionWorkspace({ jobId }: Props) {
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [mode, setMode] = useState("preparation_only");
  const [paused, setPaused] = useState(false);
  const [disabled, setDisabled] = useState(false);

  async function refresh(executionId: string) {
    const next = await getExecution(executionId);
    setWorkspace(next);
    setMode(next.policy.mode);
    setPaused(next.policy.paused);
    setDisabled(next.policy.disabled);
    return next;
  }

  useEffect(() => {
    let cancelled = false;
    setError(null);
    createPreparation(jobId)
      .then(async (created) => {
        const preparation = await getPreparation(created.id);
        if (preparation.status !== "ready") {
          throw new Error("Mark the preparation ready before execution.");
        }
        const execution = await createExecution(preparation.id);
        const policy = await getExecutionPolicy();
        if (!cancelled) {
          setWorkspace(execution);
          setMode(policy.mode);
          setPaused(policy.paused);
          setDisabled(policy.disabled);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Could not open execution.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [jobId]);

  async function handlePolicySave() {
    setBusy(true);
    setError(null);
    try {
      const policy = await updateExecutionPolicy({ mode, paused, disabled });
      setMode(policy.mode);
      setPaused(policy.paused);
      setDisabled(policy.disabled);
      if (workspace) {
        await refresh(workspace.id);
      }
      setMessage(`Execution policy is ${policy.mode}. Default remains preparation only until changed.`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not save the execution policy.");
    } finally {
      setBusy(false);
    }
  }

  async function runAction(action: "start" | "resume" | "submit") {
    if (!workspace) {
      return;
    }
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const accepted =
        action === "submit"
          ? await submitExecution(workspace.id)
          : action === "resume"
            ? await resumeExecution(workspace.id)
            : await startExecution(workspace.id);
      await waitForRun(accepted.run_id);
      const next = await refresh(workspace.id);
      if (next.status === "submitted") {
        setMessage("Recorded as submitted only after the portal confirmation.");
      } else if (next.status === "awaiting_user") {
        setMessage("A required portal question needs user input. Nothing was submitted.");
      } else if (next.status === "blocked_challenge") {
        setMessage("A simulated CAPTCHA or MFA challenge stopped the run. Nothing was submitted.");
      } else if (next.status === "duplicate_blocked") {
        setMessage("A second submission of this job was stopped as a duplicate.");
      } else if (next.status === "submission_unverified") {
        setMessage("Submit was attempted without reliable confirmation. It will not be retried automatically.");
      } else if (next.status === "awaiting_authorization") {
        setMessage("The form is filled. Authorize this execution before submit.");
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not run execution.");
      if (workspace) {
        await refresh(workspace.id).catch(() => undefined);
      }
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveAnswers(event: FormEvent) {
    event.preventDefault();
    if (!workspace) {
      return;
    }
    const payload = workspace.unresolved_fields
      .map((item) => ({
        field_key: item.field_key,
        answer_text: (answers[item.field_key] || "").trim(),
      }))
      .filter((item) => item.answer_text);
    if (payload.length === 0) {
      setError("Enter an answer for a missing question before saving.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await saveExecutionAnswers(workspace.id, payload);
      await runAction("resume");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not save answers.");
      setBusy(false);
    }
  }

  async function handleAuthorize() {
    if (!workspace) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const next = await authorizeExecution(workspace.id);
      setWorkspace(next);
      setMessage("This execution is authorized. Submit still requires a separate click.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not authorize execution.");
    } finally {
      setBusy(false);
    }
  }

  const filled = [...(workspace?.evidence || [])]
    .reverse()
    .find((item) => item.kind === "filled_form");
  const confirmation = [...(workspace?.evidence || [])]
    .reverse()
    .find((item) => item.kind === "confirmation" && item.reliable);

  return (
    <div className="mx-auto flex min-h-screen max-w-6xl flex-col gap-6 px-4 py-8">
      <header className="rounded-2xl bg-slate-900 px-6 py-5 text-white">
        <p className="text-sm uppercase tracking-[0.2em] text-amber-300">JobPilot</p>
        <h1 className="mt-1 text-3xl font-semibold">Application execution</h1>
        <p className="mt-2 max-w-3xl text-sm text-slate-300">
          Fill the synthetic local portal from a ready preparation. Real recruitment sites stay
          disabled. Submit happens only after explicit authorization and portal confirmation.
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
        <p className="text-sm text-slate-600">Opening the execution workspace…</p>
      ) : (
        <>
          <section className="rounded-2xl bg-white p-6 shadow-sm">
            <h2 className="text-lg font-semibold">{workspace.job.title || "Untitled listing"}</h2>
            <p className="text-sm text-slate-600">
              {[workspace.job.company_name, workspace.adapter_key].filter(Boolean).join(" · ")}
            </p>
            <p className="mt-1 text-sm uppercase tracking-wide text-slate-500" data-testid="execution-status">
              Execution status: {workspace.status}
            </p>
            <p className="mt-1 text-sm text-slate-600">
              Preparation status: {workspace.preparation_status || "unknown"} (ready means drafts
              only; nothing is submitted by preparation).
            </p>
            <p className="mt-2 break-all text-sm text-slate-600">
              Destination: {workspace.destination_url}
            </p>
            <p className="mt-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-950">
              Synthetic local portal. This is not a real recruitment site.
            </p>
            {workspace.login_required ? (
              <p className="mt-2 text-sm text-slate-700" data-testid="execution-login">
                Sign in manually in the JobPilot browser, then resume. JobPilot will not type the
                password.
              </p>
            ) : null}
            <p className="mt-2 text-sm text-slate-700">{workspace.disclaimer}</p>
            <div className="mt-4 grid gap-3 md:grid-cols-3">
              <label className="text-sm">
                Policy mode
                <select
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-2"
                  value={mode}
                  onChange={(event) => setMode(event.target.value)}
                >
                  <option value="preparation_only">preparation only</option>
                  <option value="assisted">assisted</option>
                  <option value="authorized_automation">authorized automation</option>
                </select>
              </label>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={paused}
                  onChange={(event) => setPaused(event.target.checked)}
                />
                Pause execution
              </label>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={disabled}
                  onChange={(event) => setDisabled(event.target.checked)}
                />
                Disable execution
              </label>
              <button
                type="button"
                className="self-end rounded-lg bg-slate-800 px-4 py-2 text-white disabled:opacity-60"
                onClick={() => {
                  void handlePolicySave();
                }}
                disabled={busy}
              >
                Save policy
              </button>
            </div>
            <div className="mt-4 flex flex-wrap gap-3">
              <button
                type="button"
                className="rounded-lg bg-amber-500 px-4 py-2 font-medium text-slate-950 disabled:opacity-60"
                onClick={() => {
                  void runAction("start");
                }}
                disabled={busy}
              >
                Fill portal form
              </button>
              <button
                type="button"
                className="rounded-lg bg-slate-800 px-4 py-2 text-white disabled:opacity-60"
                onClick={() => {
                  void runAction("resume");
                }}
                disabled={busy}
              >
                Resume
              </button>
              <button
                type="button"
                className="rounded-lg bg-slate-800 px-4 py-2 text-white disabled:opacity-60"
                onClick={() => {
                  void handleAuthorize();
                }}
                disabled={busy || workspace.status !== "awaiting_authorization"}
              >
                Authorize submit
              </button>
              <button
                type="button"
                className="rounded-lg bg-emerald-700 px-4 py-2 text-white disabled:opacity-60"
                onClick={() => {
                  void runAction("submit");
                }}
                disabled={busy || !workspace.authorized_at || workspace.status !== "awaiting_authorization"}
              >
                Submit authorized application
              </button>
              <button
                type="button"
                className="rounded-lg bg-slate-100 px-4 py-2 disabled:opacity-60"
                onClick={() => {
                  void pauseExecution(workspace.id).then((next) => setWorkspace(next));
                }}
                disabled={busy}
              >
                Pause
              </button>
              <button
                type="button"
                className="rounded-lg bg-slate-100 px-4 py-2 disabled:opacity-60"
                onClick={() => {
                  void cancelExecution(workspace.id).then((next) => setWorkspace(next));
                }}
                disabled={busy}
              >
                Cancel
              </button>
            </div>
          </section>

          {workspace.status === "awaiting_user" ? (
            <section className="rounded-2xl bg-white p-6 shadow-sm" data-testid="execution-missing">
              <h2 className="text-lg font-semibold">Needs user input</h2>
              <p className="mt-2 text-sm text-slate-600">
                A required salary, start date, or work-authorization question is unresolved. The
                portal was not submitted.
              </p>
              <ul className="mt-3 grid gap-2 text-sm">
                {workspace.unresolved_fields.map((field) => (
                  <li key={field.field_key}>
                    {field.field_label} · Needs user input
                  </li>
                ))}
              </ul>
              <form className="mt-4 grid gap-3" onSubmit={handleSaveAnswers}>
                {workspace.unresolved_fields.map((field) => (
                  <label key={field.field_key} className="grid gap-1 text-sm">
                    {field.field_label}
                    <input
                      className="rounded-lg border border-slate-300 px-3 py-2"
                      value={answers[field.field_key] || ""}
                      onChange={(event) =>
                        setAnswers((current) => ({
                          ...current,
                          [field.field_key]: event.target.value,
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
                  Save answers and refill
                </button>
              </form>
            </section>
          ) : null}

          {workspace.status === "blocked_challenge" ? (
            <section className="rounded-2xl bg-rose-50 p-6 shadow-sm" data-testid="execution-challenge">
              <h2 className="text-lg font-semibold">Challenge stop</h2>
              <p className="mt-2 text-sm">
                Simulated {workspace.challenge_kind || "CAPTCHA or MFA"} detected. JobPilot did not
                bypass the challenge and did not submit.
              </p>
              {workspace.evidence
                .filter((item) => item.kind === "challenge" && item.has_screenshot)
                .slice(-1)
                .map((item) => (
                  <img
                    key={item.id}
                    className="mt-3 max-w-full rounded-xl border border-slate-200"
                    alt="Synthetic portal challenge"
                    src={executionScreenshotUrl(workspace.id, item.id)}
                  />
                ))}
            </section>
          ) : null}

          {workspace.status === "duplicate_blocked" ? (
            <section className="rounded-2xl bg-amber-50 p-6 shadow-sm" data-testid="execution-duplicate">
              <h2 className="text-lg font-semibold">Duplicate blocked</h2>
              <p className="mt-2 text-sm">A second submission of this job was stopped.</p>
            </section>
          ) : null}

          {workspace.status === "submission_unverified" ? (
            <section className="rounded-2xl bg-amber-50 p-6 shadow-sm" data-testid="execution-unverified">
              <h2 className="text-lg font-semibold">Submission unverified</h2>
              <p className="mt-2 text-sm">
                Confirmation evidence is missing. JobPilot will not retry automatically.
              </p>
            </section>
          ) : null}

          {workspace.status === "submitted" ? (
            <section className="rounded-2xl bg-emerald-50 p-6 shadow-sm" data-testid="execution-submitted">
              <h2 className="text-lg font-semibold">Submitted after confirmation</h2>
              <p className="mt-2 text-sm">
                Confirmation id: {confirmation?.confirmation_id || "recorded"}
              </p>
            </section>
          ) : null}

          <section className="rounded-2xl bg-white p-6 shadow-sm">
            <h2 className="text-lg font-semibold">Verified mappings</h2>
            <ul className="mt-3 grid gap-2 text-sm">
              {workspace.mappings.map((item) => (
                <li key={item.field_key}>
                  {item.field_label} · {item.status}
                  {item.source_kind ? ` · ${item.source_kind}` : ""}
                  {item.mapped_value ? ` · ${item.mapped_value}` : ""}
                </li>
              ))}
            </ul>
            {workspace.tailored_cv ? (
              <p className="mt-3 text-sm" data-testid="selected-cv">
                Tailored CV selected: {workspace.tailored_cv.original_filename || workspace.tailored_cv.title}
              </p>
            ) : null}
          </section>

          {filled?.has_screenshot ? (
            <section className="rounded-2xl bg-white p-6 shadow-sm" data-testid="filled-portal">
              <h2 className="text-lg font-semibold">Filled local portal</h2>
              <img
                className="mt-3 max-w-full rounded-xl border border-slate-200"
                alt="Filled synthetic portal form"
                src={executionScreenshotUrl(workspace.id, filled.id)}
              />
            </section>
          ) : null}
        </>
      )}
    </div>
  );
}
