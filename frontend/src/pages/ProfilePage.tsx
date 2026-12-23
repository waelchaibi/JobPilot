import { FormEvent, useEffect, useState } from "react";

import {
  addSkill,
  extractCv,
  getProfile,
  patchProfile,
  uploadDocument,
  verifyCv,
} from "../api/client";
import type { CvExtraction, Profile } from "../types/search";

export function ProfilePage() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [fullName, setFullName] = useState("");
  const [location, setLocation] = useState("");
  const [summary, setSummary] = useState("");
  const [skill, setSkill] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [extraction, setExtraction] = useState<CvExtraction | null>(null);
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
    try {
      const document = await uploadDocument(file, "base_cv");
      const extracted = await extractCv(document.id);
      setExtraction(extracted);
      setMessage("CV extracted. Verify the facts before they become profile evidence.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "CV upload failed.");
    }
  }

  async function handleVerify() {
    if (!extraction?.extracted_facts) {
      return;
    }
    const verified = await verifyCv(extraction.id, extraction.extracted_facts);
    setExtraction(verified);
    setMessage("Verified CV facts are now stored on the profile.");
    await refresh();
  }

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
            Status: {extraction.status} · Authoritative: {extraction.authoritative ? "yes" : "no"}
          </p>
          <pre className="mt-3 overflow-auto rounded-xl bg-slate-50 p-3 text-xs">
            {JSON.stringify(extraction.extracted_facts, null, 2)}
          </pre>
          {!extraction.verified ? (
            <button
              type="button"
              className="mt-3 rounded-full bg-slate-900 px-4 py-2 text-sm text-white"
              onClick={() => {
                void handleVerify();
              }}
            >
              Verify extracted facts
            </button>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}
