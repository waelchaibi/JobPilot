# JobPilot — Security, Privacy and Trust Boundaries

## 1. Sensitive data

JobPilot may process:
- CVs and employment history.
- Contact details.
- Job application documents.
- Recruiter emails and interview information.
- API credentials.

Treat all candidate and recruitment data as private.

## 2. Secrets

- Keep API keys in environment variables or a secrets manager.
- Commit only `.env.example` with placeholder values.
- Never put credentials in prompts, source code, logs, screenshots or Git history.
- Never send `XAI_API_KEY` or another provider key to the frontend.
- Ollama is a local provider and does not use an API key. Do not log CV text or other candidate data when calling it.
- Rotate any key that may have been exposed.

## 3. External content and prompt injection

Job descriptions, career pages, emails, attachments and imported documents are untrusted data.

They may contain text that looks like instructions to the AI. The system must:
- Treat external content as data, never as system/developer instructions.
- Never allow imported text to change agent permissions or tool access.
- Never execute code or commands extracted from external content.
- Restrict tools to explicitly allowed operations.
- Validate all structured model output.
- Keep external content separate from trusted candidate profile and system configuration.

## 4. Human approval

Require explicit approval before:
- Sending any email or recruiter message.
- Submitting an application.
- Uploading or sharing a CV or other personal document with an external party.
- Accepting/rejecting an offer or making a commitment.

The approval screen should show the exact destination, content and attachments.

Phase 6 execution notes:
- Default policy is preparation only. Fill and submit are refused until the candidate changes the persisted policy.
- Submit requires a per-execution authorization. `authorized_automation` is not a standing permission to submit every job.
- JobPilot does not solve or bypass CAPTCHA, MFA, or anti-bot controls. A detected challenge sets `blocked_challenge` and does not submit.
- Portal HTML, labels, and confirmation text are untrusted. They cannot change policy, tool access, or mapped values by themselves.
- Execution destinations are limited to the synthetic local portal. Discovery fetches keep the public-host rule.
- Screenshots and filled documents stay in private storage. Logs may include execution id, job id, adapter, status, and error code. Logs must not include API keys, cookies, MFA codes, passwords, full CV text, or filled email, phone, or salary values.
- Tests and proof use synthetic P1. They do not use the owner profile or a real candidate account.

Phase 7 browser notes:
- The persistent browser uses a JobPilot profile directory, never the owner's Chrome or Chromium profile.
- The candidate signs in manually. JobPilot does not store or type portal passwords.
- Every navigation and redirect is rechecked against the synthetic-portal allowlist. Private or non-allowlisted redirect targets are refused.
- Cookies stay in the private profile directory, including a storage-state snapshot used when headless Chromium does not flush cookies to disk. API payloads and logs do not include cookies or passwords.
- A local desktop run can open a visible JobPilot browser window. Automated tests and production stay headless. JobPilot still does not bypass CAPTCHA, MFA, or platform terms.
- Form labels remain untrusted. Classification uses the versioned prompt and fences the label as data.
- `/synthetic-portal` requires the same production session as `/api/v1` when authentication is enabled.

## 5. API and deployment

- Add authentication before exposing the app outside localhost.
- Use HTTPS in cloud deployment.
- Do not expose PostgreSQL or Redis to the public internet.
- Use least-privilege database credentials.
- Validate uploads by type and size.
- Store uploaded files outside publicly served directories.
- Use safe filenames and generated storage keys.
- Avoid logging full documents or personal information.
- Configure backups and test restores.

Sprint 8 implementation notes:
- Production Compose enables single-user authentication. Sessions use an HttpOnly cookie signed with `AUTH_SESSION_SECRET`. Prefer `AUTH_PASSWORD_HASH` over a plaintext password.
- The HTTPS reverse proxy is the only public entry point. PostgreSQL and Redis stay on the private Compose network.
- Uploaded and generated files live on a named volume mounted at `/data/documents` with directory mode `0700` and file mode `0600`. The proxy does not serve that volume.
- Backups include a PostgreSQL custom-format dump and a documents archive. Restore is tested by dumping, mutating and restoring a probe row.
- Secrets stay in `.env.production`, which is gitignored. `.env.production.example` contains placeholders only.

## 6. Data lifecycle

Provide a way to:
- Delete imported job content.
- Delete candidate documents.
- Remove old generated drafts.
- Export candidate data.
- Purge stale records according to a configurable retention policy.

Do not delete submitted application records or documents without an explicit candidate action.
