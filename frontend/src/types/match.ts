export type Recommendation = "prioritize" | "consider" | "low_priority";

export type ScoreBreakdown = {
  technical_skills: number | null;
  experience_alignment: number | null;
  seniority_alignment: number | null;
  location_contract: number | null;
  languages: number | null;
  salary: number | null;
};

export type EvidenceRef = {
  entity_type: string;
  entity_id: string | null;
  label: string;
  detail: string | null;
};

export type RequirementMatch = {
  original_wording: string;
  canonical_skill: string | null;
  requirement_type: string;
  source_section: string;
  context: string | null;
  relationship: string;
  confidence: number;
  comparison_method: string;
  candidate_skill: string | null;
  supporting_evidence: {
    entity_type: string;
    entity_id: string | null;
    label: string;
    detail: string | null;
    source_section?: string;
    description?: string | null;
  } | null;
  evidence_strength: string;
  verification_status: string;
  semantic_similarity: number | null;
  embedding_model: string | null;
  full_skill_match: boolean;
  skill_status?: string;
};

export type MatchListItem = {
  id: string;
  job_id: string;
  candidate_id: string;
  title: string | null;
  company_name: string | null;
  location_text: string | null;
  country: string | null;
  job_status: string;
  overall_score: number | null;
  coverage: number;
  recommendation: Recommendation | string;
  scoring_version: string;
  score_disclaimer: string;
  score_is_hiring_probability: boolean;
  compatibility_status?: string;
  confidence?: number | null;
  skill_evidence_coverage?: number | null;
  created_at: string;
};

export type MatchDetail = MatchListItem & {
  score_breakdown: ScoreBreakdown;
  strengths: string[];
  gaps: string[];
  unknowns: string[];
  concerns: string[];
  missing_required_skills?: string[];
  missing_preferred_skills?: string[];
  requirement_matches?: RequirementMatch[];
  evidence_refs: EvidenceRef[];
  profile_snapshot_version: string;
  job_snapshot_version: string;
  weights_snapshot: Record<string, number>;
  match_run_id: string | null;
};

export type MatchCollection = {
  items: MatchListItem[];
  total: number;
  skip: number;
  limit: number;
  score_disclaimer: string;
  score_is_hiring_probability: boolean;
};

export type MatchHistory = {
  items: MatchDetail[];
  total: number;
  job_id: string;
};

export type MatchRunAccepted = {
  run_id: string;
  job_id: string | null;
  status: string;
  scoring_version: string;
};

export type MatchRun = {
  id: string;
  job_id: string | null;
  status: string;
  trigger_type: string;
  scoring_version: string;
  started_at: string | null;
  completed_at: string | null;
  matches_created: number;
  error_code: string | null;
  error_summary: string | null;
  created_at: string;
};

export type MatchSettings = {
  scoring_version: string;
  weights: Record<string, number>;
  default_weights: Record<string, number>;
  score_disclaimer: string;
  score_is_hiring_probability: boolean;
  semantic_matching: string;
};
