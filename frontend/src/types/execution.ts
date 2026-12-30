export type ExecutionPolicy = {
  mode: string;
  paused: boolean;
  disabled: boolean;
  adapters: Array<{ adapter_key: string; implemented: boolean; enabled: boolean }>;
  updated_at: string | null;
};

export type ExecutionMapping = {
  field_key: string;
  field_label: string;
  status: string;
  source_kind: string | null;
  source_ref: string | null;
  value_present: boolean;
  required: boolean;
  mapped_value: string | null;
};

export type ExecutionEvidence = {
  id: string;
  kind: string;
  confirmation_id: string | null;
  final_url: string | null;
  reliable: boolean;
  has_screenshot: boolean;
  created_at: string;
};

export type ExecutionWorkspace = {
  id: string;
  job_id: string;
  preparation_id: string;
  preparation_version: number;
  application_id: string | null;
  adapter_key: string;
  destination_url: string;
  status: string;
  authorization_mode: string | null;
  authorized_at: string | null;
  policy: { mode: string; paused: boolean; disabled: boolean };
  disclaimer: string;
  synthetic_portal: boolean;
  login_required?: boolean;
  job: {
    id: string;
    title: string | null;
    company_name: string | null;
    canonical_url: string | null;
  };
  preparation_status: string | null;
  tailored_cv: { id: string; title: string; version: number; original_filename: string | null } | null;
  cover_letter: { id: string; title: string; version: number; original_filename: string | null } | null;
  form: Record<string, unknown>;
  challenge_kind: string | null;
  mappings: ExecutionMapping[];
  unresolved_fields: ExecutionMapping[];
  evidence: ExecutionEvidence[];
  created_at: string;
  updated_at: string;
};

export type ExecutionRunAccepted = {
  run_id: string;
  execution_id: string;
  job_id: string;
  status: string;
  action: string;
};

export type ExecutionRun = {
  id: string;
  execution_id: string;
  job_id: string;
  action: string;
  status: string;
  adapter_key: string;
  error_code: string | null;
  error_summary: string | null;
};
