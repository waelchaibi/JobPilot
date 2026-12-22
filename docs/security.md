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

## 6. Data lifecycle

Provide a way to:
- Delete imported job content.
- Delete candidate documents.
- Remove old generated drafts.
- Export candidate data.
- Purge stale records according to a configurable retention policy.

Do not delete submitted application records or documents without an explicit candidate action.
