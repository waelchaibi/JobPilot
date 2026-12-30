import { FormEvent, useEffect, useMemo, useState } from "react";

import {
  addApplicationEvent,
  createApplication,
  getApplication,
  getApplicationInterviewPrep,
  getInterviewPrepRun,
  listApplicationEvents,
  listApplications,
  listJobs,
  listNotifications,
  markNotificationRead,
  queueInterviewPrep,
  scheduleFollowUp,
  updateApplication,
} from "../api/client";
import type {
  ApplicationEvent,
  ApplicationRecord,
  InterviewPrepRun,
  NotificationRecord,
} from "../types/application";
import type { JobListItem } from "../types/job";

const EVENT_TYPES = ["note", "recruiter_reply", "interview", "assessment", "outcome", "other"];

async function waitForInterviewPrep(runId: string): Promise<InterviewPrepRun> {
  for (let attempt = 0; attempt < 30; attempt += 1) {
    const run = await getInterviewPrepRun(runId);
    if (run.status === "succeeded" || run.status === "failed") {
      if (run.status === "failed") {
        throw new Error(run.error_summary || "Interview preparation failed.");
      }
      if (run.submitted_externally || run.knows_interviewer_questions) {
        throw new Error("Interview preparation reported an unsafe result.");
      }
      return run;
    }
    await new Promise((resolve) => setTimeout(resolve, 150));
  }
  throw new Error("Interview preparation is still running.");
}

function displayTitle(application: ApplicationRecord): string {
  return application.title || "Untitled listing";
}

export function ApplicationPipeline({
  onPrepareApplication,
}: {
  onPrepareApplication?: (jobId: string) => void;
}) {
  const [applications, setApplications] = useState<ApplicationRecord[]>([]);
  const [shortlisted, setShortlisted] = useState<JobListItem[]>([]);
  const [selected, setSelected] = useState<ApplicationRecord | null>(null);
  const [events, setEvents] = useState<ApplicationEvent[]>([]);
  const [notifications, setNotifications] = useState<NotificationRecord[]>([]);
  const [prep, setPrep] = useState<InterviewPrepRun | null>(null);
  const [jobId, setJobId] = useState("");
  const [nextStatus, setNextStatus] = useState("");
  const [notes, setNotes] = useState("");
  const [eventType, setEventType] = useState("recruiter_reply");
  const [eventDescription, setEventDescription] = useState("");
  const [followUpAt, setFollowUpAt] = useState("");
  const [followUpNote, setFollowUpNote] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const trackedJobIds = useMemo(
    () => new Set(applications.map((item) => item.job_id)),
    [applications],
  );
  const availableJobs = shortlisted.filter((job) => !trackedJobIds.has(job.id));

  async function refresh() {
    const [applicationPage, jobPage, notificationPage] = await Promise.all([
      listApplications(),
      listJobs("shortlisted"),
      listNotifications(),
    ]);
    setApplications(applicationPage.items);
    setShortlisted(jobPage.items);
    setNotifications(notificationPage.items);
    if (!jobId && jobPage.items[0]) {
      const firstOpen = jobPage.items.find(
        (job) => !applicationPage.items.some((item) => item.job_id === job.id),
      );
      if (firstOpen) {
        setJobId(firstOpen.id);
      }
    }
    return applicationPage.items;
  }

  async function inspect(applicationId: string) {
    const [current, eventPage, applicationPage] = await Promise.all([
      getApplication(applicationId),
      listApplicationEvents(applicationId),
      listApplications(),
    ]);
    setApplications(applicationPage.items);
    setSelected(current);
    setEvents(eventPage.items);
    setNotes(current.notes || "");
    setNextStatus(current.allowed_next_statuses[0] || "");
    setPrep(null);
    try {
      setPrep(await getApplicationInterviewPrep(current.id));
    } catch {
      setPrep(null);
    }
  }

  useEffect(() => {
    refresh().catch((err: unknown) => {
      setError(err instanceof Error ? err.message : "Could not load applications.");
    });
  }, []);

  async function handleCreate(event: FormEvent) {
    event.preventDefault();
    if (!jobId) {
      setError("Shortlist a job before creating an application.");
      return;
    }
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const created = await createApplication(jobId);
      await refresh();
      await inspect(created.id);
      setMessage("Application created from the shortlisted job. Nothing was submitted.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not create the application.");
    } finally {
      setBusy(false);
    }
  }

  async function handleStatus(event: FormEvent) {
    event.preventDefault();
    if (!selected || !nextStatus) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const updated = await updateApplication(selected.id, { status: nextStatus, notes });
      await inspect(updated.id);
      setMessage("Pipeline status updated. JobPilot did not submit an application or send a message.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not update the application.");
    } finally {
      setBusy(false);
    }
  }

  async function handleEvent(event: FormEvent) {
    event.preventDefault();
    if (!selected) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await addApplicationEvent(selected.id, {
        event_type: eventType,
        description: eventDescription,
      });
      setEventDescription("");
      await inspect(selected.id);
      setMessage("Timeline event recorded.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not record the event.");
    } finally {
      setBusy(false);
    }
  }

  async function handleFollowUp(event: FormEvent) {
    event.preventDefault();
    if (!selected || !followUpAt) {
      setError("Choose a follow-up time.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const iso = new Date(followUpAt).toISOString();
      await scheduleFollowUp(selected.id, iso, followUpNote);
      await inspect(selected.id);
      setMessage("Follow-up scheduled. No recruiter message was sent.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not schedule the follow-up.");
    } finally {
      setBusy(false);
    }
  }

  async function handleInterviewPrep() {
    if (!selected) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const accepted = await queueInterviewPrep(selected.id);
      const run = await waitForInterviewPrep(accepted.run_id);
      setPrep(run);
      await inspect(selected.id);
      setPrep(run);
      setMessage(
        "Interview preparation pack ready. These prompts are not the interviewer's actual questions.",
      );
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not prepare interview notes.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto grid max-w-6xl gap-6 px-4 py-6 lg:grid-cols-[320px_1fr]">
      <section className="space-y-4">
        <h1 className="text-2xl font-semibold">Application pipeline</h1>
        <p className="text-sm text-slate-600">
          Track a shortlisted job through outcome. Pipeline status is separate from execution.
          A candidate-recorded applied status is not portal confirmation.
        </p>
        <form className="space-y-2 rounded-xl bg-white p-4 shadow-sm" onSubmit={handleCreate}>
          <label className="block text-sm font-medium" htmlFor="shortlisted-job">
            Shortlisted job
          </label>
          <select
            id="shortlisted-job"
            className="w-full rounded border border-slate-300 px-3 py-2"
            value={jobId}
            onChange={(event) => setJobId(event.target.value)}
          >
            <option value="">Select a shortlisted job</option>
            {availableJobs.map((job) => (
              <option key={job.id} value={job.id}>
                {job.title || "Untitled listing"}
              </option>
            ))}
          </select>
          <button
            type="submit"
            disabled={busy}
            className="rounded-full bg-slate-900 px-4 py-2 text-sm text-white disabled:opacity-50"
          >
            Create application
          </button>
        </form>
        <ul className="space-y-2">
          {applications.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                className="w-full rounded-xl bg-white p-3 text-left shadow-sm"
                onClick={() => {
                  inspect(item.id).catch((err: unknown) => {
                    setError(err instanceof Error ? err.message : "Could not load the application.");
                  });
                }}
              >
                <div className="font-medium">{displayTitle(item)}</div>
                <div className="text-sm text-slate-600">
                  {item.company_name || "Unknown company"} · {item.status}
                </div>
              </button>
            </li>
          ))}
        </ul>
        <div className="rounded-xl bg-white p-4 shadow-sm">
          <h2 className="font-medium">Reminders</h2>
          {notifications.length === 0 ? (
            <p className="mt-2 text-sm text-slate-600">No follow-up reminders yet.</p>
          ) : (
            <ul className="mt-2 space-y-2">
              {notifications.map((item) => (
                <li key={item.id} className="text-sm">
                  <div className="font-medium">{item.title}</div>
                  <div className="text-slate-600">{item.message}</div>
                  {item.read_at ? null : (
                    <button
                      type="button"
                      className="mt-1 text-amber-800 underline"
                      onClick={() => {
                        markNotificationRead(item.id)
                          .then(() => refresh())
                          .catch((err: unknown) => {
                            setError(
                              err instanceof Error ? err.message : "Could not mark the reminder read.",
                            );
                          });
                      }}
                    >
                      Mark read
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
      <section className="space-y-4">
        {message ? <p className="rounded-xl bg-emerald-50 p-3 text-sm text-emerald-800">{message}</p> : null}
        {error ? <p className="rounded-xl bg-rose-50 p-3 text-sm text-rose-800">{error}</p> : null}
        {selected ? (
          <>
            <article className="space-y-4 rounded-xl bg-white p-5 shadow-sm">
              <header>
                <h2 className="text-xl font-semibold">{displayTitle(selected)}</h2>
                <p className="text-sm text-slate-600">
                  {selected.company_name || "Unknown company"} · {selected.status}
                </p>
                <p className="mt-2 text-sm text-slate-600">{selected.pipeline_disclaimer}</p>
                {onPrepareApplication ? (
                  <button
                    type="button"
                    className="mt-3 rounded-lg bg-amber-500 px-4 py-2 text-sm font-medium text-slate-950"
                    onClick={() => onPrepareApplication(selected.job_id)}
                  >
                    Prepare application
                  </button>
                ) : null}
              </header>
              <div id="event-timeline">
                <h3 className="font-medium">Event timeline</h3>
                <ol className="mt-3 space-y-3">
                  {events.map((item) => (
                    <li key={item.id} className="rounded-lg bg-slate-50 p-3 text-sm">
                      <div className="font-medium">{item.event_type}</div>
                      <div>{item.description}</div>
                      <div className="text-slate-500">{item.event_at}</div>
                    </li>
                  ))}
                </ol>
              </div>
              <form className="grid gap-3 md:grid-cols-2" onSubmit={handleStatus}>
                <label className="text-sm">
                  Next status
                  <select
                    className="mt-1 w-full rounded border border-slate-300 px-3 py-2"
                    value={nextStatus}
                    onChange={(event) => setNextStatus(event.target.value)}
                  >
                    {selected.allowed_next_statuses.map((status) => (
                      <option key={status} value={status}>
                        {status}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="text-sm">
                  Notes
                  <input
                    className="mt-1 w-full rounded border border-slate-300 px-3 py-2"
                    value={notes}
                    onChange={(event) => setNotes(event.target.value)}
                  />
                </label>
                <button
                  type="submit"
                  disabled={busy || selected.allowed_next_statuses.length === 0}
                  className="rounded-full bg-slate-900 px-4 py-2 text-sm text-white disabled:opacity-50"
                >
                  Update pipeline
                </button>
              </form>
              <form className="space-y-2" onSubmit={handleEvent}>
                <h3 className="font-medium">Record a timeline event</h3>
                <select
                  className="w-full rounded border border-slate-300 px-3 py-2"
                  value={eventType}
                  onChange={(event) => setEventType(event.target.value)}
                  aria-label="Event type"
                >
                  {EVENT_TYPES.map((item) => (
                    <option key={item} value={item}>
                      {item}
                    </option>
                  ))}
                </select>
                <textarea
                  className="w-full rounded border border-slate-300 px-3 py-2"
                  value={eventDescription}
                  onChange={(event) => setEventDescription(event.target.value)}
                  placeholder="Recruiter replied and asked for availability."
                  aria-label="Event description"
                />
                <button
                  type="submit"
                  disabled={busy}
                  className="rounded-full bg-slate-900 px-4 py-2 text-sm text-white disabled:opacity-50"
                >
                  Add timeline event
                </button>
              </form>
              <form className="space-y-2" onSubmit={handleFollowUp}>
                <h3 className="font-medium">Schedule follow-up</h3>
                <input
                  type="datetime-local"
                  className="w-full rounded border border-slate-300 px-3 py-2"
                  value={followUpAt}
                  onChange={(event) => setFollowUpAt(event.target.value)}
                  aria-label="Follow-up time"
                />
                <input
                  className="w-full rounded border border-slate-300 px-3 py-2"
                  value={followUpNote}
                  onChange={(event) => setFollowUpNote(event.target.value)}
                  placeholder="Optional reminder note"
                />
                <button
                  type="submit"
                  disabled={busy}
                  className="rounded-full bg-slate-100 px-4 py-2 text-sm disabled:opacity-50"
                >
                  Schedule follow-up
                </button>
              </form>
              <button
                type="button"
                disabled={busy}
                onClick={() => {
                  handleInterviewPrep().catch(() => undefined);
                }}
                className="rounded-full bg-slate-900 px-4 py-2 text-sm text-white disabled:opacity-50"
              >
                Prepare interview pack
              </button>
            </article>
            {prep?.output_pack ? (
              <article className="space-y-3 rounded-xl bg-white p-5 shadow-sm">
                <h3 className="font-medium">Interview preparation</h3>
                <p className="text-sm text-slate-600">{prep.disclaimer}</p>
                <PrepList title="Technical topics" items={prep.output_pack.technical_topics} />
                <PrepList title="Questions about your projects" items={prep.output_pack.project_questions} />
                <PrepList title="Behavioural questions" items={prep.output_pack.behavioural_questions} />
                <PrepList
                  title="System-design scenarios"
                  items={prep.output_pack.system_design_scenarios}
                />
                <PrepList
                  title="Questions to ask the employer"
                  items={prep.output_pack.questions_for_employer}
                />
                <PrepList title="Preparation checklist" items={prep.output_pack.preparation_checklist} />
              </article>
            ) : null}
          </>
        ) : (
          <p className="rounded-xl bg-white p-5 text-sm text-slate-600 shadow-sm">
            Create an application from a shortlisted job to open its timeline.
          </p>
        )}
      </section>
    </main>
  );
}

function PrepList({ title, items }: { title: string; items: string[] }) {
  return (
    <div>
      <h4 className="text-sm font-medium">{title}</h4>
      <ul className="mt-1 list-disc pl-5 text-sm text-slate-700">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  );
}
