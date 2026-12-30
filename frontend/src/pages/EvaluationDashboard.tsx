import { useEffect, useMemo, useState } from "react";

import {
  compareEvaluationCandidates,
  compareEvaluationRankings,
  evaluationCvPreviewUrl,
  evaluationCvUrl,
  exportEvaluation,
  getEvaluationJob,
  getEvaluationMatch,
  getEvaluationOverview,
  getEvaluationProfile,
  listEvaluationJobs,
  listEvaluationProfiles,
  markEvaluationJudgement,
  startEvaluationRun,
} from "../api/client";
import type { EvalJobListItem, EvalMatch, EvalOverview, EvalProfileListItem } from "../types/evaluation";

function Group({ title, items }: { title: string; items: EvalMatch["requirement_groups"]["matched"] }) {
  return (
    <section>
      <h3 className="font-medium">{title}</h3>
      {items.length === 0 ? <p className="text-sm text-slate-500">None</p> : null}
      <ul className="mt-1 space-y-1 text-sm">
        {items.map((item, index) => (
          <li key={`${title}-${index}`}>
            {item.original_wording || "requirement"} — {item.skill_status}
            {item.candidate_skill ? ` (${item.candidate_skill})` : ""}
            {item.supporting_evidence?.label ? ` · evidence: ${item.supporting_evidence.label}` : ""}
          </li>
        ))}
      </ul>
    </section>
  );
}

export function EvaluationDashboard() {
  const [overview, setOverview] = useState<EvalOverview | null>(null);
  const [profiles, setProfiles] = useState<EvalProfileListItem[]>([]);
  const [jobs, setJobs] = useState<EvalJobListItem[]>([]);
  const [profileKey, setProfileKey] = useState("P1");
  const [compareKey, setCompareKey] = useState("P7");
  const [jobKey, setJobKey] = useState("J01");
  const [profileDetail, setProfileDetail] = useState<Record<string, unknown> | null>(null);
  const [jobDetail, setJobDetail] = useState<Record<string, unknown> | null>(null);
  const [match, setMatch] = useState<EvalMatch | null>(null);
  const [comparison, setComparison] = useState<EvalMatch[] | null>(null);
  const [rankings, setRankings] = useState<Record<string, Array<Record<string, unknown>>> | null>(null);
  const [exportText, setExportText] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const selectedJob = useMemo(() => jobs.find((item) => item.job_key === jobKey) ?? null, [jobs, jobKey]);

  useEffect(() => {
    Promise.all([getEvaluationOverview(), listEvaluationProfiles(), listEvaluationJobs()])
      .then(([nextOverview, profilePage, jobPage]) => {
        setOverview(nextOverview);
        setProfiles(profilePage.items);
        setJobs(jobPage.items);
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Could not load the evaluation laboratory.");
      });
  }, []);

  useEffect(() => {
    setProfileDetail(null);
    getEvaluationProfile(profileKey)
      .then(setProfileDetail)
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Could not load the profile.");
      });
  }, [profileKey]);

  useEffect(() => {
    getEvaluationJob(jobKey)
      .then(setJobDetail)
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Could not load the job fixture.");
      });
  }, [jobKey]);

  async function handleRun() {
    setBusy(true);
    setError(null);
    try {
      const report = await startEvaluationRun();
      setMessage(`Evaluation run ${String(report.run_id)} finished.`);
      const nextOverview = await getEvaluationOverview();
      setOverview(nextOverview);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "The evaluation run failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleInspectMatch() {
    setError(null);
    try {
      setMatch(await getEvaluationMatch(profileKey, jobKey));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not load the match.");
    }
  }

  async function handleCompare() {
    setError(null);
    try {
      const payload = await compareEvaluationCandidates(jobKey, [profileKey, compareKey]);
      setComparison(payload.candidates);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not compare candidates.");
    }
  }

  async function handleRankings() {
    setError(null);
    try {
      const payload = await compareEvaluationRankings([profileKey, compareKey]);
      setRankings(payload.rankings);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not compare rankings.");
    }
  }

  async function handleExport() {
    const payload = await exportEvaluation();
    setExportText(JSON.stringify(payload, null, 2));
  }

  return (
    <div className="mx-auto flex min-h-screen max-w-6xl flex-col gap-6 px-4 py-8">
      <header className="rounded-2xl bg-slate-900 px-6 py-5 text-white">
        <p className="text-sm uppercase tracking-[0.2em] text-amber-300">JobPilot</p>
        <h1 className="mt-1 text-3xl font-semibold">Evaluation laboratory</h1>
        <p className="mt-2 max-w-3xl text-sm text-slate-300">
          Isolated multi-profile evaluation. Synthetic fixtures are not real people or real job
          opportunities. Live discovery stays on the Search page and is not mixed into this lab.
        </p>
        {overview ? (
          <p className="mt-2 text-sm text-slate-300">
            Dataset {overview.dataset.dataset_version}. {overview.dataset.profile_count} synthetic
            profiles, {overview.dataset.job_count} synthetic jobs.
          </p>
        ) : null}
      </header>

      {error ? <p className="rounded-lg bg-red-100 px-4 py-3 text-sm text-red-800">{error}</p> : null}
      {message ? <p className="rounded-lg bg-emerald-100 px-4 py-3 text-sm text-emerald-900">{message}</p> : null}

      <div className="flex flex-wrap gap-2">
        <button type="button" className="rounded-full bg-slate-900 px-4 py-2 text-sm text-white" onClick={() => void handleRun()} disabled={busy}>
          {busy ? "Running evaluation…" : "Run evaluation"}
        </button>
        <button type="button" className="rounded-full bg-slate-100 px-4 py-2 text-sm" onClick={() => void handleExport()}>
          Export results
        </button>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <label className="text-sm">
          Profile
          <select className="mt-1 w-full rounded-lg border px-3 py-2" value={profileKey} onChange={(event) => setProfileKey(event.target.value)}>
            {profiles.map((item) => (
              <option key={item.profile_key} value={item.profile_key}>
                {item.profile_key} {item.full_name} ({item.role_family})
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          Compare with
          <select className="mt-1 w-full rounded-lg border px-3 py-2" value={compareKey} onChange={(event) => setCompareKey(event.target.value)}>
            {profiles.map((item) => (
              <option key={item.profile_key} value={item.profile_key}>
                {item.profile_key} {item.full_name}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          Job
          <select className="mt-1 w-full rounded-lg border px-3 py-2" value={jobKey} onChange={(event) => setJobKey(event.target.value)}>
            {jobs.map((item) => (
              <option key={item.job_key} value={item.job_key}>
                {item.job_key} {item.title}
              </option>
            ))}
          </select>
        </label>
      </div>

      {selectedJob ? (
        <p className="rounded-lg bg-amber-100 px-4 py-3 text-sm text-amber-950" data-testid="synthetic-job-label">
          {selectedJob.fixture_label} This is not a real opportunity.
        </p>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-2" data-testid="eval-profile-cv">
        <section className="rounded-2xl bg-white p-5 shadow-sm">
          <h2 className="text-lg font-semibold">Ground-truth profile</h2>
          <pre className="mt-3 max-h-[32rem] overflow-auto whitespace-pre-wrap text-xs">
            {profileDetail
              ? JSON.stringify(profileDetail.ground_truth ?? profileDetail, null, 2)
              : "Loading profile…"}
          </pre>
        </section>
        <section className="rounded-2xl bg-white p-5 shadow-sm">
          <h2 className="text-lg font-semibold">Generated synthetic CV</h2>
          <img
            alt={`Synthetic CV for ${profileKey}`}
            className="mt-3 w-full rounded-lg border bg-white"
            src={evaluationCvPreviewUrl(profileKey)}
          />
          <p className="mt-2 text-xs text-slate-500">
            <a className="underline" href={evaluationCvUrl(profileKey)}>
              Open the source PDF
            </a>
          </p>
        </section>
      </div>

      <section className="rounded-2xl bg-white p-5 shadow-sm">
        <h2 className="text-lg font-semibold">Job fixture</h2>
        <pre className="mt-3 max-h-80 overflow-auto whitespace-pre-wrap text-xs">
          {JSON.stringify(jobDetail, null, 2)}
        </pre>
      </section>

      <div className="flex flex-wrap gap-2">
        <button type="button" className="rounded-full bg-slate-100 px-4 py-2 text-sm" onClick={() => void handleInspectMatch()}>
          View match
        </button>
        <button type="button" className="rounded-full bg-slate-100 px-4 py-2 text-sm" onClick={() => void handleCompare()}>
          Compare candidates on this job
        </button>
        <button type="button" className="rounded-full bg-slate-100 px-4 py-2 text-sm" onClick={() => void handleRankings()}>
          Compare rankings
        </button>
        <button
          type="button"
          className="rounded-full bg-slate-100 px-4 py-2 text-sm"
          onClick={() =>
            void markEvaluationJudgement({
              profile_key: profileKey,
              job_key: jobKey,
              kind: "false_positive",
            })
          }
        >
          Mark false positive
        </button>
        <button
          type="button"
          className="rounded-full bg-slate-100 px-4 py-2 text-sm"
          onClick={() =>
            void markEvaluationJudgement({
              profile_key: profileKey,
              job_key: jobKey,
              kind: "false_negative",
            })
          }
        >
          Mark false negative
        </button>
      </div>

      {match ? (
        <section className="rounded-2xl bg-white p-5 shadow-sm" data-testid="eval-match">
          <h2 className="text-lg font-semibold">
            Match {match.profile_key} × {match.job_key}: {match.overall_score ?? "insufficient evidence"} / {match.recommendation}
          </h2>
          <div className="mt-3 grid gap-3 md:grid-cols-2">
            <Group title="Matched" items={match.requirement_groups.matched} />
            <Group title="Related" items={match.requirement_groups.related} />
            <Group title="Missing" items={match.requirement_groups.missing} />
            <Group title="Uncertain" items={match.requirement_groups.uncertain} />
            <Group title="Insufficient evidence" items={match.requirement_groups.insufficient_evidence} />
          </div>
        </section>
      ) : null}

      {comparison ? (
        <section className="rounded-2xl bg-white p-5 shadow-sm" data-testid="eval-compare">
          <h2 className="text-lg font-semibold">Candidate comparison on {jobKey}</h2>
          <div className="mt-3 grid gap-4 md:grid-cols-2">
            {comparison.map((item) => (
              <article key={item.profile_key} className="rounded-xl border p-4">
                <h3 className="font-medium">{item.profile_key}</h3>
                <p className="text-sm">Score: {item.overall_score ?? "unknown"}</p>
                <p className="text-sm">Recommendation: {item.recommendation}</p>
                <p className="text-sm">Matched: {item.requirement_groups.matched.length}</p>
                <p className="text-sm">Missing: {item.requirement_groups.missing.length}</p>
              </article>
            ))}
          </div>
        </section>
      ) : null}

      {rankings ? (
        <section className="rounded-2xl bg-white p-5 shadow-sm">
          <h2 className="text-lg font-semibold">Ranking comparison</h2>
          <div className="mt-3 grid gap-4 md:grid-cols-2">
            {Object.entries(rankings).map(([key, rows]) => (
              <div key={key}>
                <h3 className="font-medium">{key}</h3>
                <ol className="mt-2 list-decimal pl-5 text-sm">
                  {rows.slice(0, 8).map((row) => (
                    <li key={String(row.job_id)}>
                      {String(row.job_id)} score {String(row.score)} {String(row.recommendation)}
                    </li>
                  ))}
                </ol>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      {exportText ? (
        <pre className="max-h-96 overflow-auto rounded-2xl bg-white p-5 text-xs shadow-sm" data-testid="eval-export">
          {exportText}
        </pre>
      ) : null}

      {overview ? (
        <p className="text-sm text-slate-600">{overview.p0.instructions}</p>
      ) : null}
    </div>
  );
}
