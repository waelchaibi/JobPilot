# JobPilot — Autonomous Workflows

## 1. Operating model

JobPilot is autonomous for research and preparation, but approval-gated for external commitments.

### Autonomous actions
- Search configured sources.
- Import and normalize listings.
- Deduplicate jobs.
- Extract requirements.
- Calculate and explain match scores.
- Update the shortlist according to configured rules.
- Prepare CV and cover-letter drafts.
- Monitor recruitment updates through authorized integrations.
- Create reminders and reports.

### Approval-required actions
- Submit a job application.
- Send an email or recruiter message.
- Submit an assessment.
- Share personal documents externally.
- Accept or reject an offer.
- Make any binding commitment.

## 2. One-click search workflow

The candidate enters a role and one or more geographical areas, then starts one Search action. Optional filters cover experience, contract, salary, work arrangement, keywords, company preferences, publication date, radius, and exclusions. Junior, graduate, entry-level, and 0–2 years listings are ranked first without being treated as a higher compatibility score.

The worker queries every enabled permitted source, records independent success or failure, normalizes listings, removes conservative duplicates, extracts unknown-safe structured fields, scores against the candidate profile, and writes a market report. Manual search remains available after saved daily or weekly searches are enabled. If a source was fetched successfully inside its configured `min_interval_seconds`, the search reuses those stored listings instead of calling the source again.

```mermaid
flowchart TD
    A[Search role and locations] --> B[Query enabled sources]
    B --> C[Normalize listings]
    C --> D[Remove duplicates and keep provenance]
    D --> E[Extract structured fields]
    E --> F[Score against profile]
    F --> G[Rank and write market report]
```

## 3. Job processing workflow

```mermaid
flowchart TD
    A[Scheduled or manual discovery] --> B[Fetch source listings]
    B --> C[Normalize source records]
    C --> D[Deduplicate]
    D --> E[Persist original listing]
    E --> F[Extract structured requirements]
    F --> G{Schema valid?}
    G -->|No| H[Retry or mark extraction failed]
    G -->|Yes| I[Calculate match]
    I --> J[Persist versioned match]
    J --> K{Above configured threshold?}
    K -->|No| L[Keep searchable]
    K -->|Yes| M[Create notification]
```

Requirements:
- Source errors are isolated.
- Re-running the workflow must not create duplicate jobs.
- Preserve the original listing.
- Validate extraction output.
- Record model, prompt and schema versions.
- Do not treat inferred requirements as explicit requirements.

## 3. Candidate matching

Initial score weights:

| Dimension | Weight |
|---|---:|
| Technical skills | 35 |
| Experience alignment | 20 |
| Seniority alignment | 15 |
| Location and contract | 15 |
| Languages | 10 |
| Salary alignment | 5 |

The weights sum to 100 and must be configurable.

Matching output should include:
- Overall compatibility score.
- Score breakdown.
- Supported strengths.
- Missing or unverified requirements.
- Potential concerns.
- Evidence references.
- Recommendation: prioritize, consider, or low priority.

Important:
- Score is not a probability of hiring.
- A skill absent from the CV is not automatically a skill the candidate lacks.
- Separate explicit requirements, preferred qualifications and inferred signals.
- Hard constraints such as country or contract preferences should be configurable and clearly explained.
- If salary is undisclosed, do not fabricate a salary score. Define how missing dimensions are handled and renormalize applicable weights.

## 4. Application preparation workflow

```mermaid
flowchart TD
    A[Candidate selects job] --> B[Retrieve job and profile]
    B --> C[Retrieve relevant evidence]
    C --> D[Map requirements to evidence]
    D --> E[Draft tailored CV suggestions]
    E --> F[Draft cover letter if useful]
    F --> G[Validate factual claims]
    G --> H{Unsupported claims?}
    H -->|Yes| I[Flag and revise or remove]
    H -->|No| J[Save versioned draft]
    I --> J
    J --> K[Candidate review]
    K --> L{Approved?}
    L -->|No| M[Revise or reject]
    L -->|Yes| N[Mark ready for candidate submission]
```

The workflow may create drafts and suggestions. It must not submit them automatically.

All claims about dates, titles, technologies, results, qualifications and language levels must be supported by candidate-provided evidence or explicitly confirmed by the candidate.

## 5. Application execution workflow

Phase 6 adds a separate execution path after a preparation is `ready`. Default policy is preparation only. The candidate may switch to assisted or authorized automation. JobPilot opens only the synthetic local portal, extracts the live form, maps verified profile facts, preparation answers, and the tailored CV, and leaves unresolved required questions for user input.

```mermaid
flowchart TD
    A[Preparation ready] --> B[Create execution]
    B --> C{Policy allows start?}
    C -->|No| D[Refuse start]
    C -->|Yes| E[Open synthetic portal]
    E --> F{Challenge or duplicate?}
    F -->|Challenge| G[blocked_challenge]
    F -->|Duplicate| H[duplicate_blocked]
    F -->|Clear| I[Fill verified fields]
    I --> J{Required field missing?}
    J -->|Yes| K[awaiting_user]
    J -->|No| L[awaiting_authorization]
    L --> M[Candidate authorizes]
    M --> N[Submit click]
    N --> O{Reliable confirmation?}
    O -->|Yes| P[submitted]
    O -->|No| Q[submission_unverified]
```

`submitted` requires an authorized submit attempt and a confirmation id on the confirmation page. If confirmation cannot be read, the status is `submission_unverified` and the run is not retried automatically. Preparation status, execution status, and pipeline status stay distinct. Real recruitment sites stay disabled.

## 5a. JobPilot Browser workflow

The candidate starts the dedicated persistent browser, opens the synthetic portal, and signs in by hand when the portal asks. Start browser waits until the worker reports ready, or shows the start error if launch fails. A local desktop run can open a visible window for that manual sign-in. JobPilot observes the login page and waits. After a restart, the same profile directory keeps the synthetic session cookie. Fill and submit still use the execution state machine. A redirect off the allowlist is refused.

## 6. Interview preparation workflow

Inputs:
- Original job description.
- Extracted job requirements.
- Candidate profile and evidence.
- CV/cover letter version used for the application.
- Company information from permitted sources, if available.

Outputs:
- Role-specific technical topics.
- Questions about the candidate's own projects.
- Behavioural questions.
- Relevant system-design scenarios.
- Candidate questions to ask the employer.
- Preparation checklist.

Do not claim to know the interviewer's actual questions.

## 7. Scheduling defaults

Initial schedule (editable):
- Morning: discover jobs.
- After ingestion: analyze and match new listings.
- Several times per day: check authorized recruitment inbox integration, if configured.
- Daily: evaluate follow-up reminders.
- Weekly: generate market and pipeline report.

Do not schedule frequent polling that violates source limits. Respect provider quotas and terms.

## 8. Learning loop

Use observed outcomes to improve search relevance, not to make unsupported predictions.

Signals:
- Candidate shortlists or dismisses a job.
- Candidate changes role preferences.
- Candidate applies or chooses not to apply.
- Recruiter responds.
- Interview invitation.
- Rejection and reason, if known.
- Offer.

The system may suggest adjustments to search terms, weights or target roles. It must explain the evidence and ask the candidate before changing important preferences automatically.
