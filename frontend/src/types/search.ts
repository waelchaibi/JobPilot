export type SearchQueryPayload = {
  role: string;
  locations: string[];
  experience_levels?: string[];
  contract_types?: string[];
  salary_min?: number;
  salary_max?: number;
  work_arrangements?: string[];
  keywords?: string[];
  company_preferences?: string[];
  published_within_days?: number;
  exclusions?: string[];
  radius_km?: number;
  prioritize_junior?: boolean;
  save?: boolean;
  cadence?: "none" | "daily" | "weekly";
  name?: string;
};

export type SearchAccepted = {
  run_id: string;
  status: string;
  stage: string;
  saved_search_id: string | null;
  task_id: string | null;
};

export type SearchRunSource = {
  id: string;
  source_id: string;
  status: string;
  fetched_count: number;
  kept_count: number;
  attribution: string | null;
  error_code: string | null;
  error_summary: string | null;
};

export type SearchRun = {
  id: string;
  saved_search_id: string | null;
  status: string;
  stage: string;
  trigger_type: string;
  query: Record<string, unknown>;
  progress: Record<string, unknown>;
  discovered_count: number;
  normalized_count: number;
  duplicate_count: number;
  analyzed_count: number;
  scored_count: number;
  result_count: number;
  error_code: string | null;
  error_summary: string | null;
  sources: SearchRunSource[];
};

export type SearchResultItem = {
  job_id: string;
  match_id: string | null;
  rank: number;
  junior_priority: boolean;
  overall_score: number | null;
  technical_skills_compared?: boolean;
  compatibility_status?: string;
  coverage: number | null;
  title: string | null;
  company_name: string | null;
  location_text: string | null;
  country: string | null;
  seniority: string | null;
  work_arrangement: string | null;
  canonical_url: string | null;
  source_urls: string[];
  source_name: string | null;
  attribution: string[];
  score_disclaimer: string;
  score_is_hiring_probability: boolean;
  strengths: string[];
  gaps: string[];
  unknowns: string[];
  recommendation: string | null;
};

export type SearchResultCollection = {
  items: SearchResultItem[];
  total: number;
  run_id: string;
  score_disclaimer: string;
  score_is_hiring_probability: boolean;
};

export type MarketReport = {
  id: string;
  search_run_id: string;
  payload: {
    coverage?: {
      sources_queried?: number;
      sources_fresh?: number;
      sources_reused?: number;
      sources_succeeded?: number;
      sources_failed?: number;
      sources_unavailable?: number;
      sources?: Array<Record<string, unknown>>;
    };
    observed?: {
      result_count?: number;
      discovered_count?: number;
      analyzed_count?: number;
      duplicates_removed?: number;
      junior_or_graduate_listings?: number;
      companies?: Array<{ name: string; count: number }>;
      locations?: Array<{ name: string; count: number }>;
      countries?: Array<{ name: string; count: number }>;
      seniority?: Array<{ name: string; count: number }>;
      work_arrangements?: Array<{ name: string; count: number }>;
      skills?: Array<{ name: string; count: number; source?: string }>;
      salary_coverage_count?: number;
      salary_unknown_count?: number;
      salary_observed_min?: number | null;
      salary_observed_max?: number | null;
    };
    estimates?: Array<{ label: string; text: string }>;
    candidate_insights?: string[];
    recommendations?: string[];
    recommendation_disclaimer?: string;
    score_disclaimer?: string;
  };
  created_at: string;
};

export type SavedSearch = {
  id: string;
  name: string;
  query: Record<string, unknown>;
  cadence: string;
  enabled: boolean;
  notify_in_app: boolean;
  last_run_at: string | null;
};

export type Profile = {
  id: string;
  full_name: string | null;
  email: string | null;
  phone: string | null;
  location: string | null;
  professional_summary: string | null;
  preferences: {
    target_roles: string[];
    target_countries: string[];
    contract_types: string[];
    work_arrangements: string[];
    seniority_levels: string[];
    languages: string[];
  };
  skills: Array<{ id: string; name: string }>;
  experience?: Array<{
    id: string;
    company: string | null;
    job_title: string | null;
    location: string | null;
    description: string | null;
  }>;
  education?: Array<{
    id: string;
    institution: string | null;
    degree: string | null;
    field_of_study: string | null;
    description: string | null;
  }>;
  projects?: Array<{
    id: string;
    name: string | null;
    description: string | null;
  }>;
};

export type CvFacts = {
  full_name?: string | null;
  email?: string | null;
  phone?: string | null;
  location?: string | null;
  professional_summary?: string | null;
  skills?: string[];
  technical_skills?: string[];
  programming_languages?: string[];
  frameworks_and_tools?: string[];
  languages?: string[];
  experience?: Array<Record<string, unknown>>;
  education?: Array<Record<string, unknown>>;
  projects?: Array<Record<string, unknown>>;
  certifications?: Array<Record<string, unknown>>;
  years_of_experience?: string | null;
  facts?: Array<Record<string, unknown>>;
};

export type CvExtraction = {
  id: string;
  document_id: string;
  status: string;
  extracted_facts: CvFacts | null;
  verified: boolean;
  authoritative: boolean;
  error_summary: string | null;
  error_code?: string | null;
  provider?: string | null;
  model_name?: string | null;
};
