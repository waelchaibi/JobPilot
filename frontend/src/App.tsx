import { useEffect, useState } from "react";

import { getAuthStatus, logout } from "./api/client";
import { ApplicationPipeline } from "./pages/ApplicationPipeline";
import { BrowserPage } from "./pages/BrowserPage";
import { DocumentReview } from "./pages/DocumentReview";
import { EvaluationDashboard } from "./pages/EvaluationDashboard";
import { ExecutionWorkspace } from "./pages/ExecutionWorkspace";
import { JobExplorer } from "./pages/JobExplorer";
import { PreparationWorkspace } from "./pages/PreparationWorkspace";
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
  | "evaluation"
  | "preparation"
  | "execution"
  | "browser";

export default function App() {
  const [view, setView] = useState<View>("search");
  const [prepareJobId, setPrepareJobId] = useState<string | null>(null);
  const [auth, setAuth] = useState<AuthStatus | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);

  function openPreparation(jobId: string) {
    setPrepareJobId(jobId);
    setView("preparation");
  }

  function openExecution(jobId: string) {
    setPrepareJobId(jobId);
    setView("execution");
  }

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
              view === "browser" ? "bg-slate-900 text-white" : "bg-slate-100"
            }`}
            onClick={() => setView("browser")}
          >
            JobPilot Browser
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
      {view === "search" ? <SearchPage onPrepareApplication={openPreparation} /> : null}
      {view === "dashboard" ? <RankedDashboard onPrepareApplication={openPreparation} /> : null}
      {view === "explorer" ? <JobExplorer onPrepareApplication={openPreparation} /> : null}
      {view === "review" ? <DocumentReview /> : null}
      {view === "applications" ? (
        <ApplicationPipeline onPrepareApplication={openPreparation} />
      ) : null}
      {view === "preparation" && prepareJobId ? (
        <PreparationWorkspace jobId={prepareJobId} onExecuteApplication={openExecution} />
      ) : null}
      {view === "execution" && prepareJobId ? <ExecutionWorkspace jobId={prepareJobId} /> : null}
      {view === "browser" ? <BrowserPage /> : null}
      {view === "weekly" ? <WeeklyReport /> : null}
      {view === "profile" ? <ProfilePage /> : null}
      {view === "evaluation" ? <EvaluationDashboard /> : null}
    </div>
  );
}
