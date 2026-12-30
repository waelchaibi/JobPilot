import { useEffect, useState } from "react";

import { getAuthStatus, logout } from "./api/client";
import { ApplicationPipeline } from "./pages/ApplicationPipeline";
import { DocumentReview } from "./pages/DocumentReview";
import { EvaluationDashboard } from "./pages/EvaluationDashboard";
import { JobExplorer } from "./pages/JobExplorer";
import { ProfilePage } from "./pages/ProfilePage";
import { RankedDashboard } from "./pages/RankedDashboard";
import { SearchPage } from "./pages/SearchPage";
import { SignIn } from "./pages/SignIn";
import { WeeklyReport } from "./pages/WeeklyReport";
import type { AuthStatus } from "./types/auth";

type View =
  | "search"
  | "dashboard"
  | "explorer"
  | "review"
  | "applications"
  | "weekly"
  | "profile"
  | "evaluation";

export default function App() {
  const [view, setView] = useState<View>("search");
  const [auth, setAuth] = useState<AuthStatus | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);

  useEffect(() => {
    getAuthStatus()
      .then(setAuth)
      .catch((err: unknown) => {
        setAuthError(err instanceof Error ? err.message : "Unable to check sign-in status.");
      });
  }, []);

  if (authError) {
    return (
      <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4">
        <p className="rounded-2xl bg-white p-8 text-sm text-red-700 shadow-sm">{authError}</p>
      </main>
    );
  }

  if (!auth) {
    return (
      <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4">
        <p className="rounded-2xl bg-white p-8 text-sm text-slate-600 shadow-sm">Checking sign-in…</p>
      </main>
    );
  }

  if (auth.auth_required && !auth.authenticated) {
    return <SignIn onSignedIn={setAuth} />;
  }

  async function handleLogout() {
    const status = await logout();
    setAuth(status);
  }

  return (
    <div>
      <nav className="border-b border-slate-200 bg-white px-4 py-3">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-2">
          <button
            type="button"
            className={`rounded-full px-4 py-2 text-sm ${
              view === "search" ? "bg-slate-900 text-white" : "bg-slate-100"
            }`}
            onClick={() => setView("search")}
          >
            Search
          </button>
          <button
            type="button"
            className={`rounded-full px-4 py-2 text-sm ${
              view === "dashboard" ? "bg-slate-900 text-white" : "bg-slate-100"
            }`}
            onClick={() => setView("dashboard")}
          >
            Ranked dashboard
          </button>
          <button
            type="button"
            className={`rounded-full px-4 py-2 text-sm ${
              view === "explorer" ? "bg-slate-900 text-white" : "bg-slate-100"
            }`}
            onClick={() => setView("explorer")}
          >
            Job explorer
          </button>
          <button
            type="button"
            className={`rounded-full px-4 py-2 text-sm ${
              view === "review" ? "bg-slate-900 text-white" : "bg-slate-100"
            }`}
            onClick={() => setView("review")}
          >
            Document review
          </button>
          <button
            type="button"
            className={`rounded-full px-4 py-2 text-sm ${
              view === "applications" ? "bg-slate-900 text-white" : "bg-slate-100"
            }`}
            onClick={() => setView("applications")}
          >
            Applications
          </button>
          <button
            type="button"
            className={`rounded-full px-4 py-2 text-sm ${
              view === "weekly" ? "bg-slate-900 text-white" : "bg-slate-100"
            }`}
            onClick={() => setView("weekly")}
          >
            Weekly report
          </button>
          <button
            type="button"
            className={`rounded-full px-4 py-2 text-sm ${
              view === "profile" ? "bg-slate-900 text-white" : "bg-slate-100"
            }`}
            onClick={() => setView("profile")}
          >
            Profile
          </button>
          <button
            type="button"
            className={`rounded-full px-4 py-2 text-sm ${
              view === "evaluation" ? "bg-slate-900 text-white" : "bg-slate-100"
            }`}
            onClick={() => setView("evaluation")}
          >
            Evaluation
          </button>
          {auth.auth_required ? (
            <button
              type="button"
              className="ml-auto rounded-full bg-slate-100 px-4 py-2 text-sm"
              onClick={() => {
                void handleLogout();
              }}
            >
              Sign out
            </button>
          ) : null}
        </div>
      </nav>
      {view === "search" ? <SearchPage /> : null}
      {view === "dashboard" ? <RankedDashboard /> : null}
      {view === "explorer" ? <JobExplorer /> : null}
      {view === "review" ? <DocumentReview /> : null}
      {view === "applications" ? <ApplicationPipeline /> : null}
      {view === "weekly" ? <WeeklyReport /> : null}
      {view === "profile" ? <ProfilePage /> : null}
      {view === "evaluation" ? <EvaluationDashboard /> : null}
    </div>
  );
}
