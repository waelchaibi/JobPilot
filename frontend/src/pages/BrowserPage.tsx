import { FormEvent, useEffect, useState } from "react";

import {
  confirmBrowserLogin,
  getBrowser,
  openBrowserUrl,
  restartBrowser,
  startBrowser,
  stopBrowser,
} from "../api/client";
import type { JobPilotBrowser } from "../types/browser";

export function BrowserPage() {
  const [browser, setBrowser] = useState<JobPilotBrowser | null>(null);
  const [url, setUrl] = useState("http://127.0.0.1:8000/synthetic-portal/jobs/j11/apply");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function refresh() {
    const next = await getBrowser();
    setBrowser(next);
    return next;
  }

  useEffect(() => {
    refresh().catch((err: unknown) => {
      setError(err instanceof Error ? err.message : "Could not read the JobPilot browser.");
    });
  }, []);

  async function waitUntilSettled(current: JobPilotBrowser): Promise<JobPilotBrowser> {
    let next = current;
    for (let attempt = 0; attempt < 130 && next.status === "starting"; attempt += 1) {
      await new Promise((resolve) => {
        window.setTimeout(resolve, 1000);
      });
      next = await getBrowser();
      setBrowser(next);
    }
    return next;
  }

  async function run(action: () => Promise<JobPilotBrowser>) {
    setBusy(true);
    setError(null);
    try {
      const next = await waitUntilSettled(await action());
      setBrowser(next);
      if (next.status === "failed" && next.last_error_summary) {
        setError(next.last_error_summary);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "The JobPilot browser command failed.");
      await refresh().catch(() => undefined);
    } finally {
      setBusy(false);
    }
  }

  async function handleOpen(event: FormEvent) {
    event.preventDefault();
    await run(() => openBrowserUrl(url.trim()));
  }

  return (
    <div className="mx-auto flex min-h-screen max-w-6xl flex-col gap-6 px-4 py-8">
      <header className="rounded-2xl bg-slate-900 px-6 py-5 text-white">
        <p className="text-sm uppercase tracking-[0.2em] text-amber-300">JobPilot</p>
        <h1 className="mt-1 text-3xl font-semibold">JobPilot Browser</h1>
        <p className="mt-2 max-w-3xl text-sm text-slate-300">
          This is a dedicated persistent browser. Sign in yourself. JobPilot never types a password,
          MFA code, or CAPTCHA answer. Opening a site does not mean that platform is supported.
        </p>
      </header>

      {error ? (
        <p className="rounded-lg bg-rose-100 px-4 py-3 text-sm text-rose-900" role="alert">
          {error}
        </p>
      ) : null}

      {!browser ? (
        <p className="text-sm text-slate-600">Reading the JobPilot browser…</p>
      ) : (
        <section className="rounded-2xl bg-white p-6 shadow-sm">
          <p className="text-sm uppercase tracking-wide text-slate-500" data-testid="browser-status">
            Browser status: {browser.status}
          </p>
          <p className="mt-2 text-sm text-slate-700" data-testid="browser-login">
            Login state: {browser.login_state}
          </p>
          <p className="mt-2 text-sm text-slate-700" data-testid="browser-site">
            Current site: {browser.current_host || "none"}
          </p>
          <p className="mt-1 break-all text-sm text-slate-600">
            Current page: {browser.current_url || "none"}
          </p>
          <p className="mt-2 text-sm text-slate-700">
            Profile lock: {browser.locked ? `held by ${browser.lock_owner}` : "free"}
          </p>
          {browser.last_error_summary ? (
            <p className="mt-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-950">
              {browser.last_error_summary}
            </p>
          ) : null}
          <p className="mt-3 text-sm text-slate-700">{browser.disclaimer}</p>
          <p className="mt-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-950">
            Automated tests use the synthetic local portal only. Real recruitment platforms are not
            supported.
          </p>
          {browser.status === "awaiting_login" ? (
            <p className="mt-3 text-sm text-slate-700" data-testid="browser-login-wait">
              Sign in manually in the JobPilot browser, then confirm. JobPilot will not type the
              password.
            </p>
          ) : null}
          {browser.status === "blocked_challenge" ? (
            <p className="mt-3 text-sm text-rose-800" data-testid="browser-challenge">
              Complete the CAPTCHA or MFA challenge yourself. JobPilot will not bypass it.
            </p>
          ) : null}
          <div className="mt-4 flex flex-wrap gap-3">
            <button
              type="button"
              className="rounded-lg bg-amber-500 px-4 py-2 font-medium text-slate-950 disabled:opacity-60"
              onClick={() => {
                void run(startBrowser);
              }}
              disabled={busy}
            >
              Start browser
            </button>
            <button
              type="button"
              className="rounded-lg bg-slate-800 px-4 py-2 text-white disabled:opacity-60"
              onClick={() => {
                void run(restartBrowser);
              }}
              disabled={busy}
            >
              Restart browser
            </button>
            <button
              type="button"
              className="rounded-lg bg-slate-100 px-4 py-2 disabled:opacity-60"
              onClick={() => {
                void run(stopBrowser);
              }}
              disabled={busy}
            >
              Stop browser
            </button>
            <button
              type="button"
              className="rounded-lg bg-slate-100 px-4 py-2 disabled:opacity-60"
              onClick={() => {
                void run(getBrowser);
              }}
              disabled={busy}
            >
              Refresh
            </button>
            <button
              type="button"
              className="rounded-lg bg-emerald-700 px-4 py-2 text-white disabled:opacity-60"
              onClick={() => {
                void run(confirmBrowserLogin);
              }}
              disabled={busy}
            >
              I have signed in
            </button>
          </div>
          <form className="mt-4 grid gap-3 md:grid-cols-[1fr_auto]" onSubmit={handleOpen}>
            <label className="text-sm">
              Allowlisted synthetic portal URL
              <input
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2"
                value={url}
                onChange={(event) => setUrl(event.target.value)}
              />
            </label>
            <button
              type="submit"
              className="self-end rounded-lg bg-slate-800 px-4 py-2 text-white disabled:opacity-60"
              disabled={busy}
            >
              Open page
            </button>
          </form>
        </section>
      )}
    </div>
  );
}
