export type EvalProfileListItem = {
  profile_key: string;
  id: string;
  full_name: string;
  role_family: string;
  seniority: string;
  cv_language: string;
  cv_layout: string;
  synthetic: boolean;
};

export type EvalJobListItem = {
  job_key: string;
  id: string;
  title: string;
  company_name: string;
  location_text: string;
  seniority: string | null;
  contract_type: string | null;
  synthetic: boolean;
  not_a_real_opportunity: boolean;
  fixture_label: string;
  coverage_tags: string[];
};

export type EvalOverview = {
  dataset: {
    dataset_version: string;
    profile_count: number;
    job_count: number;
    synthetic_only: boolean;
  };
  p0: { profile_id: string; instructions: string };
  latest_run_id: string | null;
  latest_metrics: Record<string, unknown> | null;
  live_discovery_separate: boolean;
};

export type RequirementMatch = {
  original_wording?: string;
  skill_status?: string;
  relationship?: string;
  candidate_skill?: string | null;
  supporting_evidence?: { label?: string; detail?: string | null } | null;
};

export type EvalMatch = {
  profile_key: string;
  job_key: string;
  overall_score: number | null;
  recommendation: string;
  coverage: number;
  fixture_label: string;
  not_a_real_opportunity: boolean;
  strengths: string[];
  gaps: string[];
  unknowns: string[];
  concerns: string[];
  requirement_groups: {
    matched: RequirementMatch[];
    related: RequirementMatch[];
    missing: RequirementMatch[];
    uncertain: RequirementMatch[];
    insufficient_evidence: RequirementMatch[];
  };
};
