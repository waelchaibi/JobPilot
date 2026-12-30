export type PreparationQuestion = {
  question_key: string;
  question_text: string;
  status: string;
  answer_text: string | null;
  source_evidence_ref: string | null;
};

export type PreparationDocument = {
  id: string;
  document_type: string;
  title: string;
  version: number;
  mime_type: string;
  body_text: string | null;
  approval_status: string;
  unsupported_claim_count: number;
};

export type PreparationClaim = {
  claim_text: string;
  claim_kind: string;
  validation_status: string;
};

export type PreparationWorkspace = {
  id: string;
  candidate_id: string;
  job_id: string;
  application_id: string | null;
  status: string;
  current_version: number;
  profile_snapshot_hash: string | null;
  job_snapshot_hash: string | null;
  submitted_externally: boolean;
  allowed_next_statuses: string[];
  disclaimer: string;
  job: {
    id: string;
    title: string | null;
    company_name: string | null;
    location_text: string | null;
    original_description: string;
    status: string;
  };
  analysis: {
    fixture_label?: string | null;
    gaps?: string[];
    supported_requirements?: string[];
    requirements?: Array<{ name: string; requirement_type?: string }>;
    [key: string]: unknown;
  };
  questions: PreparationQuestion[];
  tailored_cv: PreparationDocument | null;
  cover_letter: PreparationDocument | null;
  claims: PreparationClaim[];
  versions: number[];
  created_at: string;
  updated_at: string;
};

export type PreparationRunAccepted = {
  run_id: string;
  preparation_id: string;
  job_id: string;
  status: string;
  submitted_externally: boolean;
};

export type PreparationRun = {
  id: string;
  preparation_id: string;
  status: string;
  error_code: string | null;
  error_summary: string | null;
  submitted_externally: boolean;
};

export type PreparationCompare = {
  master_cv: {
    id: string;
    title: string;
    version: number;
    extracted_text: string | null;
    mime_type: string;
    sha256: string;
  } | null;
  tailored_cv: {
    id: string;
    title: string;
    version: number;
    body_text: string | null;
    mime_type: string;
  } | null;
  master_unchanged: boolean;
  submitted_externally: boolean;
};

export type PreparationListItem = {
  id: string;
  job_id: string;
  status: string;
  current_version: number;
  title: string | null;
  company_name: string | null;
  submitted_externally: boolean;
  updated_at: string;
};
