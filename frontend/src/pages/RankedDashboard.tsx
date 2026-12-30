import { FormEvent, useEffect, useState } from "react";

import {
  getMatch,
  getMatchRun,
  getMatchSettings,
  listJobMatchHistory,
  listMatches,
  recalculateMatches,
  updateMatchSettings,
} from "../api/client";
import type { MatchDetail, MatchListItem, MatchSettings } from "../types/match";

const DIMENSION_LABELS: Record<string, string> = {
  technical_skills: "Technical skills",
  experience_alignment: "Experience alignment",
  seniority_alignment: "Seniority alignment",
  location_contract: "Location and contract",
  languages: "Languages",
  salary: "Salary alignment",
};

function formatScore(score: number | null, status?: string): string {
  if (status === "insufficient_evidence" || score === null) {
    return "Insufficient evidence";
  }
  return score.toFixed(1);
}

function displayTitle(match: MatchListItem | MatchDetail): string {
  return match.title || "Untitled listing";
}

async function waitForRun(runId: string): Promise<void> {
  for (let attempt = 0; attempt < 20; attempt += 1) {
    const run = await getMatchRun(runId);
    if (run.status === "succeeded" || run.status === "failed") {
      if (run.status === "failed") {
        throw new Error(run.error_summary || "Match recalculation failed.");
      }
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 150));
  }
  throw new Error("Match recalculation is still running.");
}

export function RankedDashboard({
  onPrepareApplication,
}: {
  onPrepareApplication?: (jobId: string) => void;
}) {
  const [matches, setMatches] = useState<MatchListItem[]>([]);
  const [selected, setSelected] = useState<MatchDetail | null>(null);
  const [history, setHistory] = useState<MatchDetail[]>([]);
  const [settings, setSettings] = useState<MatchSettings | null>(null);
  const [weights, setWeights] = useState<Record<string, number>>({});
  const [minimumScore, setMinimumScore] = useState("");
  const [disclaimer, setDisclaimer] = useState(
    "This score is a prioritization aid for ranking opportunities. It is not a probability of interview, hiring, or success.",
  );
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function refresh(filter?: number) {
    const page = await listMatches(filter);
    const items = page.items ?? [];
    setMatches(items);
    if (page.score_disclaimer) {
      setDisclaimer(page.score_disclaimer);
    }
    return items;
  }

  useEffect(() => {
    Promise.all([refresh(), getMatchSettings()])
      .then(([, nextSettings]) => {
        setSettings(nextSettings);
        setWeights(nextSettings.weights);
        setDisclaimer(nextSettings.score_disclaimer);
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Could not load ranked matches.");
      });
  }, []);

  async function inspectMatch(matchId: string) {
    setError(null);
    try {
      const detail = await getMatch(matchId);
      setSelected(detail);
      const jobHistory = await listJobMatchHistory(detail.job_id);
      setHistory(jobHistory.items);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not load the match explanation.");
    }
  }

  async function handleRecalculate() {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const accepted = await recalculateMatches();
      await waitForRun(accepted.run_id);
      const items = await refresh(minimumScore ? Number(minimumScore) : undefined);
      setMessage("Matches recalculated. The same profile, job, and scoring version reproduce the same score.");
      if (selected) {
        const current = items.find((item) => item.job_id === selected.job_id);
        if (current) {
          await inspectMatch(current.id);
        }
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not recalculate matches.");
    } finally {
      setBusy(false);
    }
  }

  async function handleFilter(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const parsed = minimumScore.trim() === "" ? undefined : Number(minimumScore);
      await refresh(parsed);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not filter matches.");
    }
  }

  async function handleSaveWeights(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const saved = await updateMatchSettings(weights);
      setSettings(saved);
      setWeights(saved.weights);
      setMessage("Scoring weights saved. Recalculate matches to apply them.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not save scoring weights.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto flex min-h-screen max-w-6xl flex-col gap-6 px-4 py-8">
      <header className="rounded-2xl bg-slate-900 px-6 py-5 text-white">
        <p className="text-sm uppercase tracking-[0.2em] text-amber-300">JobPilot</p>
        <h1 className="mt-1 text-3xl font-semibold">Ranked dashboard</h1>
        <p className="mt-2 max-w-3xl text-sm text-slate-300" data-testid="score-disclaimer">
          {disclaimer}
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
        <div className="flex flex-wrap items-end justify-between gap-3">
          <form className="flex flex-wrap items-end gap-3" onSubmit={handleFilter}>
            <label className="grid gap-1 text-sm">
              Minimum score
              <input
                className="rounded-lg border border-slate-300 px-3 py-2"
                value={minimumScore}
                onChange={(event) => setMinimumScore(event.target.value)}
                inputMode="decimal"
              />
            </label>
            <button className="rounded-lg bg-slate-800 px-4 py-2 text-white" type="submit">
              Apply filter
            </button>
          </form>
          <button
            className="rounded-lg bg-amber-500 px-4 py-2 font-medium text-slate-950 disabled:opacity-60"
            type="button"
            onClick={handleRecalculate}
            disabled={busy}
          >
            Recalculate matches
          </button>
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
        <section className="rounded-2xl bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold">Ranked matches</h2>
          <ul className="mt-4 grid gap-2">
            {matches.length === 0 ? (
              <li className="text-sm text-slate-500">
                No ranked matches yet. Import and analyze jobs, then recalculate.
              </li>
            ) : null}
            {matches.map((match, index) => (
              <li key={match.id}>
                <button
                  type="button"
                  className={`w-full rounded-xl border px-4 py-3 text-left ${
                    selected?.id === match.id ? "border-amber-500 bg-amber-50" : "border-slate-200"
                  }`}
                  onClick={() => inspectMatch(match.id)}
                >
                  <div className="flex items-center justify-between gap-3">
                    <span className="font-medium">
                      {index + 1}. {displayTitle(match)}
                    </span>
                    <span className="text-sm font-semibold">
                      {formatScore(match.overall_score, match.compatibility_status)}
                    </span>
                  </div>
                  <p className="mt-1 text-sm text-slate-600">
                    {[match.company_name, match.location_text].filter(Boolean).join(" · ") ||
                      "Details were not provided"}
                  </p>
                  <p className="mt-1 text-xs uppercase tracking-wide text-slate-500">
                    Coverage {match.coverage.toFixed(1)}%
                    {match.compatibility_status === "insufficient_evidence" ||
                    match.overall_score === null
                      ? ""
                      : ` · ${match.recommendation.replace("_", " ")}`}
                  </p>
                </button>
              </li>
            ))}
          </ul>
        </section>

        <section className="rounded-2xl bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold">Score breakdown</h2>
          {selected ? (
            <div className="mt-4 grid gap-4" data-testid="score-breakdown">
              <div>
                <h3 className="text-2xl font-semibold">{displayTitle(selected)}</h3>
                {onPrepareApplication ? (
                  <button
                    type="button"
                    className="w-fit rounded-lg bg-amber-500 px-4 py-2 text-sm font-medium text-slate-950"
                    onClick={() => onPrepareApplication(selected.job_id)}
                  >
                    Prepare application
                  </button>
                ) : null}
                <p className="text-sm text-slate-600">
                  Ranking score {formatScore(selected.overall_score, selected.compatibility_status)} ·
                  coverage {selected.coverage.toFixed(1)}% · version {selected.scoring_version}
                  {selected.compatibility_status === "insufficient_evidence"
                    ? " · location and other compared dimensions do not establish overall compatibility"
                    : ""}
                </p>
                <p className="mt-2 text-sm text-slate-700">{selected.score_disclaimer}</p>
              </div>
              <dl className="grid gap-2">
                {Object.entries(selected.score_breakdown).map(([key, value]) => (
                  <div key={key} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2">
                    <dt>{DIMENSION_LABELS[key] || key}</dt>
                    <dd>{formatScore(value)}</dd>
                  </div>
                ))}
              </dl>
              <ExplanationList title="Strengths" items={selected.strengths} empty="No supported strengths yet." />
              <ExplanationList title="Unknowns" items={selected.unknowns} empty="No unknown dimensions." />
              <ExplanationList title="Concerns" items={selected.concerns} empty="No concerns recorded." />
              <ExplanationList title="Gaps" items={selected.gaps} empty="No confirmed gaps." />
              <ExplanationList
                title="Missing required skills"
                items={selected.missing_required_skills ?? []}
                empty="No missing required skills recorded."
              />
              <ExplanationList
                title="Missing preferred skills"
                items={selected.missing_preferred_skills ?? []}
                empty="No missing preferred skills recorded."
              />
              <div data-testid="requirement-matches">
                <h4 className="text-sm font-semibold uppercase tracking-wide text-slate-500">
                  Requirement relationships
                </h4>
                {(selected.requirement_matches ?? []).length === 0 ? (
                  <p className="mt-2 text-sm text-slate-500">No requirement relationships recorded.</p>
                ) : (
                  <ul className="mt-2 grid gap-1 text-sm">
                    {(selected.requirement_matches ?? []).map((item) => (
                      <li key={`${item.original_wording}-${item.relationship}`}>
                        {item.original_wording}: {item.relationship.replace("_", " ")}
                        {item.skill_status ? ` · ${item.skill_status.split("_").join(" ")}` : ""}
                        {item.candidate_skill ? ` · candidate skill ${item.candidate_skill}` : ""}
                        {item.canonical_skill ? ` · canonical ${item.canonical_skill}` : ""}
                        {item.full_skill_match ? " · full skill match" : " · not a full skill match"}
                        {item.supporting_evidence
                          ? ` · evidence ${item.supporting_evidence.entity_type}: ${item.supporting_evidence.label}`
                          : ""}
                        {` · confidence ${item.confidence.toFixed(2)}`}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
              <div>
                <h4 className="text-sm font-semibold uppercase tracking-wide text-slate-500">
                  Evidence references
                </h4>
                {selected.evidence_refs.length === 0 ? (
                  <p className="mt-2 text-sm text-slate-500">No candidate evidence was cited.</p>
                ) : (
                  <ul className="mt-2 grid gap-1 text-sm">
                    {selected.evidence_refs.map((item) => (
                      <li key={`${item.entity_type}-${item.entity_id}-${item.label}`}>
                        {item.entity_type}: {item.label}
                        {item.detail ? ` — ${item.detail}` : ""}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
              <div>
                <h4 className="text-sm font-semibold uppercase tracking-wide text-slate-500">
                  Match history
                </h4>
                <ul className="mt-2 grid gap-1 text-sm">
                  {history.map((item) => (
                    <li key={item.id}>
                      {new Date(item.created_at).toISOString()} · score{" "}
                      {formatScore(item.overall_score, item.compatibility_status)} ·
                      version {item.scoring_version}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          ) : (
            <p className="mt-4 text-sm text-slate-500">
              Select a ranked job to inspect the score breakdown and evidence.
            </p>
          )}
        </section>
      </div>

      {settings ? (
        <section className="rounded-2xl bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold">Scoring weights</h2>
          <p className="mt-2 text-sm text-slate-600">{settings.semantic_matching}</p>
          <form className="mt-4 grid gap-3 md:grid-cols-3" onSubmit={handleSaveWeights}>
            {Object.entries(weights).map(([key, value]) => (
              <label key={key} className="grid gap-1 text-sm">
                {DIMENSION_LABELS[key] || key}
                <input
                  className="rounded-lg border border-slate-300 px-3 py-2"
                  type="number"
                  min="0"
                  step="0.1"
                  value={value}
                  onChange={(event) =>
                    setWeights((current) => ({ ...current, [key]: Number(event.target.value) }))
                  }
                />
              </label>
            ))}
            <button
              className="w-fit rounded-lg bg-slate-800 px-4 py-2 text-white disabled:opacity-60"
              type="submit"
              disabled={busy}
            >
              Save weights
            </button>
          </form>
        </section>
      ) : null}
    </div>
  );
}

function ExplanationList({
  title,
  items,
  empty,
}: {
  title: string;
  items: string[];
  empty: string;
}) {
  return (
    <div>
      <h4 className="text-sm font-semibold uppercase tracking-wide text-slate-500">{title}</h4>
      {items.length === 0 ? (
        <p className="mt-2 text-sm text-slate-500">{empty}</p>
      ) : (
        <ul className="mt-2 grid gap-1 text-sm">
          {items.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
