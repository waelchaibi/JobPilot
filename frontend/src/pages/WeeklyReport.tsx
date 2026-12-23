import { useEffect, useState } from "react";

import { getWeeklyReport } from "../api/client";
import type { WeeklyReport as WeeklyReportRecord } from "../types/application";

export function WeeklyReport() {
  const [report, setReport] = useState<WeeklyReportRecord | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getWeeklyReport()
      .then(setReport)
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Could not load the weekly report.");
      });
  }, []);

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6">
      <header className="rounded-2xl bg-slate-900 px-6 py-5 text-white">
        <p className="text-sm uppercase tracking-[0.2em] text-amber-300">JobPilot</p>
        <h1 className="mt-1 text-3xl font-semibold">Weekly report</h1>
        <p className="mt-2 max-w-2xl text-sm text-slate-300">
          Discovery volume, match distribution, application conversion, and follow-up workload for
          the current week. Scores are not hiring probabilities.
        </p>
      </header>
      {error ? <p className="rounded-xl bg-rose-50 p-3 text-sm text-rose-800">{error}</p> : null}
      {report ? (
        <section className="space-y-4 rounded-xl bg-white p-5 shadow-sm">
          <p className="text-sm text-slate-600">
            Week {report.payload.week_start} to {report.payload.week_end}
          </p>
          <div className="grid gap-3 md:grid-cols-3">
            <Metric label="Jobs discovered" value={report.payload.jobs_discovered} />
            <Metric label="Jobs shortlisted" value={report.payload.jobs_shortlisted} />
            <Metric label="Applications" value={report.payload.applications_total} />
            <Metric label="Applied or later" value={report.payload.applications_applied_or_later} />
            <Metric label="Follow-ups due" value={report.payload.follow_ups_due} />
            <Metric label="Current matches" value={report.payload.current_matches} />
          </div>
          <div>
            <h2 className="font-medium">Pipeline</h2>
            <ul className="mt-2 grid gap-2 md:grid-cols-3">
              {Object.entries(report.payload.applications_by_status).map(([status, count]) => (
                <li key={status} className="rounded-lg bg-slate-50 px-3 py-2 text-sm">
                  {status}: {count}
                </li>
              ))}
            </ul>
          </div>
          <div>
            <h2 className="font-medium">Match score distribution</h2>
            <ul className="mt-2 grid gap-2 md:grid-cols-4">
              {Object.entries(report.payload.match_score_distribution).map(([bucket, count]) => (
                <li key={bucket} className="rounded-lg bg-slate-50 px-3 py-2 text-sm">
                  {bucket}: {count}
                </li>
              ))}
            </ul>
            <p className="mt-2 text-sm text-slate-600">{report.payload.score_disclaimer}</p>
          </div>
          <div>
            <h2 className="font-medium">Observed skill demand</h2>
            {report.payload.observed_skill_demand.length === 0 ? (
              <p className="mt-2 text-sm text-slate-600">No extracted skill demand this week.</p>
            ) : (
              <ul className="mt-2 space-y-1 text-sm">
                {report.payload.observed_skill_demand.map((item) => (
                  <li key={item.name}>
                    {item.name}: {item.count}
                  </li>
                ))}
              </ul>
            )}
          </div>
          <p className="text-sm text-slate-600">{report.payload.learning_loop_note}</p>
        </section>
      ) : (
        <p className="rounded-xl bg-white p-5 text-sm text-slate-600 shadow-sm">Loading weekly report.</p>
      )}
    </main>
  );
}

function Metric({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-lg bg-slate-50 p-4">
      <div className="text-sm text-slate-600">{label}</div>
      <div className="text-2xl font-semibold">{value}</div>
    </div>
  );
}
