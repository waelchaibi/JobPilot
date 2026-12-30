import { FormEvent, useEffect, useMemo, useState } from "react";

import {
  getMarketReport,
  getMatch,
  getNotificationPreferences,
  getSearchResults,
  getSearchRun,
  listSavedSearches,
  listSearchHistory,
  patchNotificationPreferences,
  startSearch,
  updateSavedSearch,
} from "../api/client";
import type { MatchDetail } from "../types/match";
import type { MarketReport, SavedSearch, SearchResultItem, SearchRun } from "../types/search";

const TERMINAL = new Set(["succeeded", "failed", "partial"]);

function CountList({ items }: { items?: Array<{ name: string; count: number }> }) {
  if (!items || items.length === 0) {
    return <p className="mt-2 text-sm text-slate-500">None observed.</p>;
  }
  return (
    <ul className="mt-2 grid gap-1 text-sm">
      {items.map((item) => (
        <li key={item.name}>
          {item.name}: {item.count}
        </li>
      ))}
    </ul>
  );
}

function splitList(value: string): string[] {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

async function waitForSearch(runId: string, onUpdate: (run: SearchRun) => void): Promise<SearchRun> {
  for (let attempt = 0; attempt < 360; attempt += 1) {
    const run = await getSearchRun(runId);
    onUpdate(run);
    if (TERMINAL.has(run.status)) {
      return run;
    }
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  throw new Error("The search is still running.");
}

export function SearchPage({
  onPrepareApplication,
}: {
  onPrepareApplication?: (jobId: string) => void;
}) {
  const [role, setRole] = useState("AI Engineer");
  const [locations, setLocations] = useState("France, Luxembourg");
  const [experience, setExperience] = useState("Junior, Graduate");
  const [contract, setContract] = useState("");
  const [salaryMin, setSalaryMin] = useState("");
  const [arrangements, setArrangements] = useState("");
  const [keywords, setKeywords] = useState("");
  const [companies, setCompanies] = useState("");
  const [publishedDays, setPublishedDays] = useState("");
  const [exclusions, setExclusions] = useState("");
  const [radius, setRadius] = useState("");
  const [cadence, setCadence] = useState<"none" | "daily" | "weekly">("none");
  const [run, setRun] = useState<SearchRun | null>(null);
  const [results, setResults] = useState<SearchResultItem[]>([]);
  const [selected, setSelected] = useState<SearchResultItem | null>(null);
  const [match, setMatch] = useState<MatchDetail | null>(null);
  const [report, setReport] = useState<MarketReport | null>(null);
  const [history, setHistory] = useState<SearchRun[]>([]);
  const [saved, setSaved] = useState<SavedSearch[]>([]);
  const [notifyOnComplete, setNotifyOnComplete] = useState(true);
  const [notifyOnRecurring, setNotifyOnRecurring] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function refreshHistory() {
    const [runs, savedSearches] = await Promise.all([listSearchHistory(), listSavedSearches()]);
    setHistory(runs.items);
    setSaved(savedSearches.items);
  }

  useEffect(() => {
    Promise.all([refreshHistory(), getNotificationPreferences()])
      .then(([, prefs]) => {
        setNotifyOnComplete(prefs.in_app_on_search_complete);
        setNotifyOnRecurring(prefs.in_app_on_recurring_search);
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Could not load search history.");
      });
  }, []);

  async function loadRun(runId: string) {
    const [nextResults, nextReport] = await Promise.all([
      getSearchResults(runId),
      getMarketReport(runId),
    ]);
    setResults(nextResults.items);
    setReport(nextReport);
    setSelected(nextResults.items[0] ?? null);
    if (nextResults.items[0]?.match_id) {
      setMatch(await getMatch(nextResults.items[0].match_id));
    } else {
      setMatch(null);
    }
  }

  async function handleSearch(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setResults([]);
    setReport(null);
    setMatch(null);
    try {
      const accepted = await startSearch({
        role: role.trim(),
        locations: splitList(locations),
        experience_levels: splitList(experience),
        contract_types: splitList(contract),
        salary_min: salaryMin.trim() ? Number(salaryMin) : undefined,
        work_arrangements: splitList(arrangements),
        keywords: splitList(keywords),
        company_preferences: splitList(companies),
        published_within_days: publishedDays.trim() ? Number(publishedDays) : undefined,
        exclusions: splitList(exclusions),
        radius_km: radius.trim() ? Number(radius) : undefined,
        prioritize_junior: true,
        save: true,
        cadence,
      });
      const finished = await waitForSearch(accepted.run_id, setRun);
      setRun(finished);
      if (finished.status === "failed") {
        throw new Error(finished.error_summary || "The search failed.");
      }
      await loadRun(finished.id);
      await refreshHistory();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Search failed.");
    } finally {
      setBusy(false);
    }
  }

  async function inspectResult(item: SearchResultItem) {
    setSelected(item);
    if (item.match_id) {
      setMatch(await getMatch(item.match_id));
    } else {
      setMatch(null);
    }
  }

  const stageLabel = useMemo(() => run?.stage?.split("_").join(" ") ?? "idle", [run]);

  return (
    <div className="mx-auto flex min-h-screen max-w-6xl flex-col gap-6 px-4 py-8">
      <header className="rounded-2xl bg-slate-900 px-6 py-5 text-white">
        <p className="text-sm uppercase tracking-[0.2em] text-amber-300">JobPilot</p>
        <h1 className="mt-2 text-2xl font-semibold">Search</h1>
        <p className="mt-2 max-w-3xl text-sm text-slate-200">
          One search queries enabled permitted sources, removes duplicates, analyzes listings, and
          ranks them against the candidate profile. Junior, graduate, entry-level, and 0–2 years
          listings rank first. Other levels stay unless you exclude them. Scores are not hiring
          probabilities.
        </p>
      </header>

      <form className="grid gap-4 rounded-2xl bg-white p-6 shadow-sm" onSubmit={handleSearch}>
        <div className="grid gap-4 md:grid-cols-2">
          <label className="grid gap-1 text-sm">
            Job role
            <input
              className="rounded-lg border border-slate-300 px-3 py-2"
              value={role}
              onChange={(event) => setRole(event.target.value)}
              required
            />
          </label>
          <label className="grid gap-1 text-sm">
            Geographical area
            <input
              className="rounded-lg border border-slate-300 px-3 py-2"
              value={locations}
              onChange={(event) => setLocations(event.target.value)}
              required
            />
          </label>
          <label className="grid gap-1 text-sm">
            Experience
            <input
              className="rounded-lg border border-slate-300 px-3 py-2"
              value={experience}
              onChange={(event) => setExperience(event.target.value)}
              placeholder="Optional. Junior levels rank first."
            />
          </label>
          <label className="grid gap-1 text-sm">
            Contract
            <input
              className="rounded-lg border border-slate-300 px-3 py-2"
              value={contract}
              onChange={(event) => setContract(event.target.value)}
            />
          </label>
          <label className="grid gap-1 text-sm">
            Minimum salary
            <input
              className="rounded-lg border border-slate-300 px-3 py-2"
              value={salaryMin}
              onChange={(event) => setSalaryMin(event.target.value)}
            />
          </label>
          <label className="grid gap-1 text-sm">
            Remote / hybrid / on-site
            <input
              className="rounded-lg border border-slate-300 px-3 py-2"
              value={arrangements}
              onChange={(event) => setArrangements(event.target.value)}
            />
          </label>
          <label className="grid gap-1 text-sm">
            Keywords
            <input
              className="rounded-lg border border-slate-300 px-3 py-2"
              value={keywords}
              onChange={(event) => setKeywords(event.target.value)}
            />
          </label>
          <label className="grid gap-1 text-sm">
            Company preferences
            <input
              className="rounded-lg border border-slate-300 px-3 py-2"
              value={companies}
              onChange={(event) => setCompanies(event.target.value)}
            />
          </label>
          <label className="grid gap-1 text-sm">
            Published within days
            <input
              className="rounded-lg border border-slate-300 px-3 py-2"
              value={publishedDays}
              onChange={(event) => setPublishedDays(event.target.value)}
            />
          </label>
          <label className="grid gap-1 text-sm">
            Exclusions
            <input
              className="rounded-lg border border-slate-300 px-3 py-2"
              value={exclusions}
              onChange={(event) => setExclusions(event.target.value)}
            />
          </label>
          <label className="grid gap-1 text-sm">
            Radius km
            <input
              className="rounded-lg border border-slate-300 px-3 py-2"
              value={radius}
              onChange={(event) => setRadius(event.target.value)}
            />
          </label>
          <label className="grid gap-1 text-sm">
            Recurring search
            <select
              className="rounded-lg border border-slate-300 px-3 py-2"
              value={cadence}
              onChange={(event) => setCadence(event.target.value as "none" | "daily" | "weekly")}
            >
              <option value="none">Manual only</option>
              <option value="daily">Daily</option>
              <option value="weekly">Weekly</option>
            </select>
          </label>
        </div>
        <button
          type="submit"
          className="w-fit rounded-full bg-slate-900 px-5 py-2 text-sm text-white disabled:opacity-60"
          disabled={busy}
        >
          Search
        </button>
      </form>

      {error ? <p className="rounded-2xl bg-red-50 p-4 text-sm text-red-700">{error}</p> : null}

      {run ? (
        <section className="rounded-2xl bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold">Progress</h2>
          <p className="mt-2 text-sm" data-testid="search-progress">
            Status: {run.status} · Stage: {stageLabel}
          </p>
          <p className="mt-1 text-sm text-slate-600">
            Discovered {run.discovered_count} · Normalized {run.normalized_count} · Duplicates removed{" "}
            {run.duplicate_count} · Analyzed {run.analyzed_count} · Scored {run.scored_count}
          </p>
          <ul className="mt-3 grid gap-1 text-sm">
            {run.sources.map((source) => (
              <li key={source.id}>
                {source.attribution || "Source"}: {source.status}
                {source.error_summary ? ` — ${source.error_summary}` : ""}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[1.2fr_0.8fr]">
        <section className="rounded-2xl bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold">Ranked results</h2>
          {results.length === 0 ? (
            <p className="mt-3 text-sm text-slate-500">No ranked listings yet.</p>
          ) : (
            <ul className="mt-4 grid gap-2">
              {results.map((item) => (
                <li key={item.job_id}>
                  <button
                    type="button"
                    className="w-full rounded-xl border border-slate-200 px-4 py-3 text-left"
                    onClick={() => {
                      void inspectResult(item);
                    }}
                  >
                    <span className="font-medium">{item.title || "Untitled listing"}</span>
                    <span className="mt-1 block text-sm text-slate-600">
                      {item.company_name || "Unknown company"} · {item.location_text || "Unknown location"} ·
                      {item.compatibility_status === "insufficient_evidence" ||
                      item.technical_skills_compared === false ||
                      item.overall_score === null
                        ? "insufficient evidence"
                        : `score ${item.overall_score.toFixed(1)}`}
                      {item.technical_skills_compared === false
                        ? " · technical skills not compared"
                        : ""}
                      {item.coverage === null || item.coverage === undefined
                        ? ""
                        : ` · coverage ${item.coverage.toFixed(0)}%`}
                      {item.junior_priority ? " · junior priority" : ""}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-2xl bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold">Job detail</h2>
          {selected ? (
            <div className="mt-3 grid gap-2 text-sm">
              <p className="font-medium">{selected.title}</p>
              <p>
                {selected.company_name || "Unknown company"} · {selected.location_text || "Unknown"}
              </p>
              {onPrepareApplication ? (
                <button
                  type="button"
                  className="w-fit rounded-lg bg-amber-500 px-4 py-2 font-medium text-slate-950"
                  onClick={() => onPrepareApplication(selected.job_id)}
                >
                  Prepare application
                </button>
              ) : null}
              <p>Attribution: {selected.attribution.join(", ") || selected.source_name || "Unknown"}</p>
              {(selected.source_urls?.length ? selected.source_urls : selected.canonical_url ? [selected.canonical_url] : []).map(
                (url) => (
                  <a key={url} className="text-slate-900 underline" href={url} target="_blank" rel="noreferrer">
                    Original listing
                  </a>
                ),
              )}
              <p data-testid="search-score-disclaimer">{selected.score_disclaimer}</p>
              <p>
                {selected.compatibility_status === "insufficient_evidence" ||
                selected.technical_skills_compared === false ||
                selected.overall_score === null
                  ? "Compatibility: insufficient evidence"
                  : `Score ${selected.overall_score.toFixed(1)}`}
                {match ? ` · coverage ${match.coverage.toFixed(0)}%` : ""}.
                {selected.technical_skills_compared === false || selected.overall_score === null
                  ? " Location and other compared dimensions stay visible. They do not establish overall job compatibility."
                  : " Unknown dimensions are excluded from the score."}
              </p>
              {match || selected.strengths.length ? (
                <div>
                  <h3 className="mt-2 font-semibold">Match explanation</h3>
                  <ul className="mt-2 grid gap-1">
                    {(match?.strengths ?? selected.strengths).map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                  {(match?.requirement_matches ?? []).length ? (
                    <div className="mt-3" data-testid="requirement-matches">
                      <h4 className="font-semibold">Requirement relationships</h4>
                      <ul className="mt-2 grid gap-2">
                        {(match?.requirement_matches ?? []).map((item) => (
                          <li key={`${item.original_wording}-${item.relationship}`}>
                            <span className="font-medium">{item.original_wording}</span>
                            {": "}
                            {item.relationship.replace("_", " ")}
                            {item.candidate_skill ? ` · candidate skill ${item.candidate_skill}` : ""}
                            {item.canonical_skill ? ` · canonical ${item.canonical_skill}` : ""}
                            {item.skill_status
                              ? ` · ${item.skill_status.split("_").join(" ")}`
                              : ""}
                            {item.full_skill_match ? " · full skill match" : " · not a full skill match"}
                            {item.supporting_evidence
                              ? ` · evidence ${item.supporting_evidence.entity_type}: ${item.supporting_evidence.label}`
                              : ""}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                  {(match?.gaps ?? selected.gaps).length ? (
                    <p className="mt-2 text-slate-600">
                      Gaps: {(match?.gaps ?? selected.gaps).join(" ")}
                    </p>
                  ) : null}
                  {(match?.missing_required_skills ?? []).length ? (
                    <p className="mt-2 text-slate-600">
                      Missing required skills: {(match?.missing_required_skills ?? []).join(", ")}
                    </p>
                  ) : null}
                  {(match?.missing_preferred_skills ?? []).length ? (
                    <p className="mt-2 text-slate-600">
                      Missing preferred skills: {(match?.missing_preferred_skills ?? []).join(", ")}
                    </p>
                  ) : null}
                  {(match?.unknowns ?? selected.unknowns).length ? (
                    <p className="mt-2 text-slate-600">
                      Unknowns: {(match?.unknowns ?? selected.unknowns).join(" ")}
                    </p>
                  ) : null}
                </div>
              ) : (
                <p>No match explanation is available yet.</p>
              )}
            </div>
          ) : (
            <p className="mt-3 text-sm text-slate-500">Select a listing to inspect the match explanation.</p>
          )}
        </section>
      </div>

      {report ? (
        <section className="rounded-2xl bg-white p-6 shadow-sm" data-testid="market-report">
          <h2 className="text-lg font-semibold">Market intelligence</h2>
          <p className="mt-2 text-sm text-slate-600">
            Sources queried {report.payload.coverage?.sources_queried ?? 0} · fresh{" "}
            {report.payload.coverage?.sources_fresh ?? report.payload.coverage?.sources_succeeded ?? 0}{" "}
            · reused {report.payload.coverage?.sources_reused ?? 0} · failed{" "}
            {report.payload.coverage?.sources_failed ?? 0}
          </p>
          <h3 className="mt-4 text-sm font-semibold uppercase tracking-wide text-slate-500">Overview</h3>
          <ul className="mt-2 grid gap-1 text-sm">
            <li>Discovered listings: {report.payload.observed?.discovered_count ?? 0}</li>
            <li>Analyzed listings: {report.payload.observed?.analyzed_count ?? 0}</li>
            <li>Ranked listings: {report.payload.observed?.result_count ?? 0}</li>
            <li>Duplicates removed: {report.payload.observed?.duplicates_removed ?? 0}</li>
            <li>Junior or graduate listings: {report.payload.observed?.junior_or_graduate_listings ?? 0}</li>
          </ul>
          <h3 className="mt-4 text-sm font-semibold uppercase tracking-wide text-slate-500">Skills</h3>
          <CountList items={report.payload.observed?.skills} />
          <h3 className="mt-4 text-sm font-semibold uppercase tracking-wide text-slate-500">Experience</h3>
          <CountList items={report.payload.observed?.seniority} />
          <h3 className="mt-4 text-sm font-semibold uppercase tracking-wide text-slate-500">Geography</h3>
          <CountList items={report.payload.observed?.countries} />
          <CountList items={report.payload.observed?.locations} />
          <h3 className="mt-4 text-sm font-semibold uppercase tracking-wide text-slate-500">Salary coverage</h3>
          <p className="mt-2 text-sm">
            Listed on {report.payload.observed?.salary_coverage_count ?? 0} ranked listings. Unknown on{" "}
            {report.payload.observed?.salary_unknown_count ?? 0}.
            {report.payload.observed?.salary_observed_min != null &&
            report.payload.observed?.salary_observed_max != null
              ? ` Observed listed range ${report.payload.observed.salary_observed_min} to ${report.payload.observed.salary_observed_max}.`
              : " No listed salary range."}
          </p>
          <h3 className="mt-4 text-sm font-semibold uppercase tracking-wide text-slate-500">Candidate insights</h3>
          <ul className="mt-2 grid gap-1 text-sm">
            {(report.payload.candidate_insights ?? []).map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
          <h3 className="mt-4 text-sm font-semibold uppercase tracking-wide text-slate-500">Estimates</h3>
          <ul className="mt-2 grid gap-1 text-sm">
            {(report.payload.estimates ?? []).map((item) => (
              <li key={item.text}>
                {item.label}: {item.text}
              </li>
            ))}
          </ul>
          <h3 className="mt-4 text-sm font-semibold uppercase tracking-wide text-slate-500">
            Recommendations
          </h3>
          <ul className="mt-2 grid gap-1 text-sm">
            {(report.payload.recommendations ?? []).map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
          <p className="mt-2 text-sm text-slate-600">{report.payload.recommendation_disclaimer}</p>
        </section>
      ) : null}

      <section className="rounded-2xl bg-white p-6 shadow-sm">
        <h2 className="text-lg font-semibold">Search history</h2>
        <ul className="mt-3 grid gap-2 text-sm">
          {history.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                className="text-left underline"
                onClick={() => {
                  setRun(item);
                  void loadRun(item.id);
                }}
              >
                {String(item.query.role || "Search")} · {item.status} · {item.result_count} results
              </button>
            </li>
          ))}
        </ul>
        <h3 className="mt-4 font-semibold">Saved searches</h3>
        <ul className="mt-2 grid gap-2 text-sm">
          {saved.map((item) => (
            <li key={item.id} className="flex flex-wrap items-center gap-2">
              <span>
                {item.name} · {item.cadence}
              </span>
              <button
                type="button"
                className="rounded-full bg-slate-100 px-3 py-1"
                onClick={() => {
                  void updateSavedSearch(item.id, {
                    cadence: item.cadence === "none" ? "daily" : "none",
                  }).then(() => refreshHistory());
                }}
              >
                {item.cadence === "none" ? "Make daily" : "Manual only"}
              </button>
            </li>
          ))}
        </ul>
        <h3 className="mt-4 font-semibold">Notification preferences</h3>
        <label className="mt-2 flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={notifyOnComplete}
            onChange={(event) => {
              const next = event.target.checked;
              setNotifyOnComplete(next);
              void patchNotificationPreferences({ in_app_on_search_complete: next });
            }}
          />
          Notify when a search finishes
        </label>
        <label className="mt-2 flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={notifyOnRecurring}
            onChange={(event) => {
              const next = event.target.checked;
              setNotifyOnRecurring(next);
              void patchNotificationPreferences({ in_app_on_recurring_search: next });
            }}
          />
          Notify when a recurring search finishes
        </label>
      </section>
    </div>
  );
}
