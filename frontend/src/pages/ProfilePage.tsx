import { FormEvent, useEffect, useState } from "react";

import {
  addSkill,
  extractCv,
  getProfile,
  patchProfile,
  rejectCv,
  uploadDocument,
  verifyCv,
} from "../api/client";
import type { CvExtraction, CvFacts, Profile } from "../types/search";

const REVIEWABLE = new Set(["succeeded", "partial"]);

function emptyFacts(): CvFacts {
  return {
    full_name: "",
    email: "",
    phone: "",
    location: "",
    professional_summary: "",
    skills: [],
    technical_skills: [],
    programming_languages: [],
    frameworks_and_tools: [],
    experience: [],
    education: [],
    projects: [],
    certifications: [],
    languages: [],
    years_of_experience: "",
    facts: [],
  };
}

function factsFromExtraction(extraction: CvExtraction): CvFacts {
  const source = extraction.extracted_facts ?? {};
  return {
    ...emptyFacts(),
    ...source,
    skills: source.skills ?? [],
    languages: source.languages ?? [],
    experience: source.experience ?? [],
    education: source.education ?? [],
    projects: source.projects ?? [],
    certifications: source.certifications ?? [],
  };
}

function listText(items: string[] | undefined): string {
  return (items ?? []).join(", ");
}

function splitList(value: string): string[] {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

function recordLabel(item: Record<string, unknown>, keys: string[]): string {
  for (const key of keys) {
    const value = item[key];
    if (typeof value === "string" && value.trim()) {
      return value;
    }
  }
  return "Untitled";
}

export function ProfilePage() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [fullName, setFullName] = useState("");
  const [location, setLocation] = useState("");
  const [summary, setSummary] = useState("");
  const [skill, setSkill] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [extraction, setExtraction] = useState<CvExtraction | null>(null);
  const [draftFacts, setDraftFacts] = useState<CvFacts>(emptyFacts());
  const [overwriteExisting, setOverwriteExisting] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    const next = await getProfile();
    setProfile(next);
    setFullName(next.full_name || "");
    setLocation(next.location || "");
    setSummary(next.professional_summary || "");
  }

  useEffect(() => {
    refresh().catch((err: unknown) => {
      setError(err instanceof Error ? err.message : "Could not load the profile.");
    });
  }, []);

  async function handleSave(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const next = await patchProfile({
        full_name: fullName || null,
        location: location || null,
        professional_summary: summary || null,
      });
      setProfile(next);
      setMessage("Profile saved.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not save the profile.");
    }
  }

  async function handleSkill(event: FormEvent) {
    event.preventDefault();
    if (!skill.trim()) {
      return;
    }
    await addSkill(skill.trim());
    setSkill("");
    await refresh();
  }

  async function handleUpload(event: FormEvent) {
    event.preventDefault();
    if (!file) {
      return;
    }
    setError(null);
    setMessage(null);
    try {
      const document = await uploadDocument(file, "base_cv");
      const extracted = await extractCv(document.id);
      setExtraction(extracted);
      setDraftFacts(factsFromExtraction(extracted));
      if (extracted.status === "succeeded") {
        setMessage("CV facts extracted. Review and verify them before they become profile evidence.");
      } else if (extracted.status === "partial") {
        setMessage("Partial CV extraction. Review the incomplete facts before verifying.");
      } else if (extracted.status === "empty") {
        setError("No facts were extracted. This is not a successful extraction.");
      } else {
        setError(
          extracted.error_summary ||
            "CV extraction did not succeed. Check the AI provider configuration and try again.",
        );
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "CV upload failed.");
    }
  }

  async function handleVerify() {
    if (!extraction || !REVIEWABLE.has(extraction.status)) {
      return;
    }
    setError(null);
    const verified = await verifyCv(extraction.id, draftFacts, overwriteExisting);
    setExtraction(verified);
    setMessage("Verified CV facts are now stored on the profile.");
    await refresh();
  }

  async function handleReject() {
    if (!extraction) {
      return;
    }
    const rejected = await rejectCv(extraction.id);
    setExtraction(rejected);
    setMessage("Extracted CV facts were rejected and were not applied to the profile.");
  }

  const reviewable = Boolean(extraction && REVIEWABLE.has(extraction.status) && !extraction.verified);
  const verifiedProfile = Boolean(profile && (profile.skills.length || profile.full_name));

  return (
    <div className="mx-auto flex min-h-screen max-w-4xl flex-col gap-6 px-4 py-8">
      <header className="rounded-2xl bg-slate-900 px-6 py-5 text-white">
        <p className="text-sm uppercase tracking-[0.2em] text-amber-300">JobPilot</p>
        <h1 className="mt-2 text-2xl font-semibold">Profile</h1>
        <p className="mt-2 text-sm text-slate-200">
          Extracted CV facts stay unverified until you confirm them.
        </p>
      </header>
      {error ? <p className="rounded-2xl bg-red-50 p-4 text-sm text-red-700">{error}</p> : null}
      {message ? <p className="rounded-2xl bg-emerald-50 p-4 text-sm text-emerald-800">{message}</p> : null}

      <form className="grid gap-3 rounded-2xl bg-white p-6 shadow-sm" onSubmit={handleSave}>
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-lg font-semibold">Verified profile</h2>
          <p className="text-sm text-slate-600">{verifiedProfile ? "Verified facts on file" : "Unverified"}</p>
        </div>
        <label className="grid gap-1 text-sm">
          Full name
          <input
            className="rounded-lg border border-slate-300 px-3 py-2"
            value={fullName}
            onChange={(event) => setFullName(event.target.value)}
          />
        </label>
        <label className="grid gap-1 text-sm">
          Location
          <input
            className="rounded-lg border border-slate-300 px-3 py-2"
            value={location}
            onChange={(event) => setLocation(event.target.value)}
          />
        </label>
        <label className="grid gap-1 text-sm">
          Professional summary
          <textarea
            className="rounded-lg border border-slate-300 px-3 py-2"
            value={summary}
            onChange={(event) => setSummary(event.target.value)}
          />
        </label>
        <button type="submit" className="w-fit rounded-full bg-slate-900 px-4 py-2 text-sm text-white">
          Save profile
        </button>
      </form>

      <section className="grid gap-3 rounded-2xl bg-white p-6 shadow-sm">
        <h2 className="text-lg font-semibold">Experience and education</h2>
        <p className="text-sm text-slate-600">
          {(profile?.experience ?? [])
            .map((item) => [item.job_title, item.company].filter(Boolean).join(" · "))
            .join("; ") || "No verified experience yet."}
        </p>
        {(profile?.education ?? []).length ? (
          <ul className="grid gap-1 text-sm text-slate-600">
            {(profile?.education ?? []).map((item) => (
              <li key={item.id}>
                {[item.degree, item.institution].filter(Boolean).join(" · ") || "Education recorded"}
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-slate-600">No verified education yet.</p>
        )}
        <p className="text-sm text-slate-600">
          Languages: {(profile?.preferences.languages ?? []).join(", ") || "None recorded."}
        </p>
      </section>

      <form className="grid gap-3 rounded-2xl bg-white p-6 shadow-sm" onSubmit={handleSkill}>
        <h2 className="text-lg font-semibold">Skills</h2>
        <p className="text-sm text-slate-600">
          {(profile?.skills ?? []).map((item) => item.name).join(", ") || "No skills yet."}
        </p>
        <label className="grid gap-1 text-sm">
          Add skill
          <input
            className="rounded-lg border border-slate-300 px-3 py-2"
            value={skill}
            onChange={(event) => setSkill(event.target.value)}
          />
        </label>
        <button type="submit" className="w-fit rounded-full bg-slate-100 px-4 py-2 text-sm">
          Add skill
        </button>
      </form>

      <form className="grid gap-3 rounded-2xl bg-white p-6 shadow-sm" onSubmit={handleUpload}>
        <h2 className="text-lg font-semibold">Master CV</h2>
        <label className="grid gap-1 text-sm">
          Master CV file
          <input
            type="file"
            accept=".pdf,.txt,.md"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          />
        </label>
        <button type="submit" className="w-fit rounded-full bg-slate-900 px-4 py-2 text-sm text-white">
          Upload and extract
        </button>
      </form>

      {extraction ? (
        <section className="rounded-2xl bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold">CV verification</h2>
          <p className="mt-2 text-sm">
            Status: {extraction.status} · Authoritative: {extraction.authoritative ? "yes" : "no"} ·{" "}
            {extraction.verified ? "Verified" : "Unverified"}
          </p>
          {extraction.provider ? (
            <p className="mt-1 text-sm text-slate-600">
              Provider: {extraction.provider}
              {extraction.model_name ? ` · Model: ${extraction.model_name}` : ""}
            </p>
          ) : null}
          {extraction.status === "empty" ? (
            <p className="mt-3 text-sm text-red-700">
              Extraction finished with no facts. Empty extraction is not treated as success.
            </p>
          ) : null}
          {REVIEWABLE.has(extraction.status) ? (
            <div className="mt-4 grid gap-3">
              <label className="grid gap-1 text-sm">
                Extracted full name
                <input
                  className="rounded-lg border border-slate-300 px-3 py-2"
                  value={draftFacts.full_name || ""}
                  onChange={(event) =>
                    setDraftFacts((current) => ({ ...current, full_name: event.target.value }))
                  }
                />
              </label>
              <label className="grid gap-1 text-sm">
                Extracted email
                <input
                  className="rounded-lg border border-slate-300 px-3 py-2"
                  value={draftFacts.email || ""}
                  onChange={(event) =>
                    setDraftFacts((current) => ({ ...current, email: event.target.value }))
                  }
                />
              </label>
              <label className="grid gap-1 text-sm">
                Extracted phone
                <input
                  className="rounded-lg border border-slate-300 px-3 py-2"
                  value={draftFacts.phone || ""}
                  onChange={(event) =>
                    setDraftFacts((current) => ({ ...current, phone: event.target.value }))
                  }
                />
              </label>
              <label className="grid gap-1 text-sm">
                Extracted location
                <input
                  className="rounded-lg border border-slate-300 px-3 py-2"
                  value={draftFacts.location || ""}
                  onChange={(event) =>
                    setDraftFacts((current) => ({ ...current, location: event.target.value }))
                  }
                />
              </label>
              <label className="grid gap-1 text-sm">
                Extracted summary
                <textarea
                  className="rounded-lg border border-slate-300 px-3 py-2"
                  value={draftFacts.professional_summary || ""}
                  onChange={(event) =>
                    setDraftFacts((current) => ({
                      ...current,
                      professional_summary: event.target.value,
                    }))
                  }
                />
              </label>
              <label className="grid gap-1 text-sm">
                Extracted skills
                <input
                  className="rounded-lg border border-slate-300 px-3 py-2"
                  value={listText(draftFacts.skills)}
                  onChange={(event) =>
                    setDraftFacts((current) => ({ ...current, skills: splitList(event.target.value) }))
                  }
                />
              </label>
              <label className="grid gap-1 text-sm">
                Programming languages
                <input
                  className="rounded-lg border border-slate-300 px-3 py-2"
                  value={listText(draftFacts.programming_languages)}
                  onChange={(event) =>
                    setDraftFacts((current) => ({
                      ...current,
                      programming_languages: splitList(event.target.value),
                    }))
                  }
                />
              </label>
              <label className="grid gap-1 text-sm">
                Frameworks and tools
                <input
                  className="rounded-lg border border-slate-300 px-3 py-2"
                  value={listText(draftFacts.frameworks_and_tools)}
                  onChange={(event) =>
                    setDraftFacts((current) => ({
                      ...current,
                      frameworks_and_tools: splitList(event.target.value),
                    }))
                  }
                />
              </label>
              <label className="grid gap-1 text-sm">
                Extracted languages
                <input
                  className="rounded-lg border border-slate-300 px-3 py-2"
                  value={listText(draftFacts.languages)}
                  onChange={(event) =>
                    setDraftFacts((current) => ({
                      ...current,
                      languages: splitList(event.target.value),
                    }))
                  }
                />
              </label>
              <label className="grid gap-1 text-sm">
                Years or duration of experience
                <input
                  className="rounded-lg border border-slate-300 px-3 py-2"
                  value={draftFacts.years_of_experience || ""}
                  onChange={(event) =>
                    setDraftFacts((current) => ({
                      ...current,
                      years_of_experience: event.target.value,
                    }))
                  }
                />
              </label>
              <div>
                <h3 className="text-sm font-semibold">Experience</h3>
                <ul className="mt-2 grid gap-1 text-sm">
                  {(draftFacts.experience ?? []).map((item, index) => (
                    <li key={`experience-${index}`}>
                      {[
                        recordLabel(item, ["job_title", "title", "company", "description"]),
                        typeof item.duration === "string" ? item.duration : "",
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <h3 className="text-sm font-semibold">Education</h3>
                <ul className="mt-2 grid gap-1 text-sm">
                  {(draftFacts.education ?? []).map((item, index) => (
                    <li key={`education-${index}`}>
                      {recordLabel(item, ["degree", "title", "institution", "school", "description"])}
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <h3 className="text-sm font-semibold">Projects and certifications</h3>
                <ul className="mt-2 grid gap-1 text-sm">
                  {(draftFacts.projects ?? []).map((item, index) => (
                    <li key={`project-${index}`}>{recordLabel(item, ["name", "title"])}</li>
                  ))}
                  {(draftFacts.certifications ?? []).map((item, index) => (
                    <li key={`cert-${index}`}>{recordLabel(item, ["name", "title"])}</li>
                  ))}
                </ul>
              </div>
              {(draftFacts.facts ?? []).length ? (
                <div>
                  <h3 className="text-sm font-semibold">Evidence</h3>
                  <ul className="mt-2 grid gap-1 text-sm">
                    {(draftFacts.facts ?? []).map((item, index) => (
                      <li key={`fact-${index}`}>
                        {String(item.field || "fact")}: {String(item.value || "")} (
                        {String(item.origin || "explicit")})
                        {item.evidence_text ? ` — ${String(item.evidence_text)}` : ""}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          ) : (
            <pre className="mt-3 overflow-auto rounded-xl bg-slate-50 p-3 text-xs">
              {JSON.stringify(extraction.extracted_facts, null, 2)}
            </pre>
          )}
          {reviewable ? (
            <div className="mt-3 flex flex-wrap gap-3">
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={overwriteExisting}
                  onChange={(event) => setOverwriteExisting(event.target.checked)}
                />
                Replace existing profile fields
              </label>
              <button
                type="button"
                className="rounded-full bg-slate-900 px-4 py-2 text-sm text-white"
                onClick={() => {
                  void handleVerify();
                }}
              >
                Verify extracted facts
              </button>
              <button
                type="button"
                className="rounded-full bg-slate-100 px-4 py-2 text-sm"
                onClick={() => {
                  void handleReject();
                }}
              >
                Reject extracted facts
              </button>
            </div>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}
