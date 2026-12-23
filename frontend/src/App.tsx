import { useState } from "react";

import { ApplicationPipeline } from "./pages/ApplicationPipeline";
import { DocumentReview } from "./pages/DocumentReview";
import { JobExplorer } from "./pages/JobExplorer";
import { RankedDashboard } from "./pages/RankedDashboard";
import { WeeklyReport } from "./pages/WeeklyReport";

type View = "dashboard" | "explorer" | "review" | "applications" | "weekly";

export default function App() {
  const [view, setView] = useState<View>("dashboard");

  return (
    <div>
      <nav className="border-b border-slate-200 bg-white px-4 py-3">
        <div className="mx-auto flex max-w-6xl gap-2">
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
        </div>
      </nav>
      {view === "dashboard" ? <RankedDashboard /> : null}
      {view === "explorer" ? <JobExplorer /> : null}
      {view === "review" ? <DocumentReview /> : null}
      {view === "applications" ? <ApplicationPipeline /> : null}
      {view === "weekly" ? <WeeklyReport /> : null}
    </div>
  );
}
