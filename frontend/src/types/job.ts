export type JobStatus = "new" | "shortlisted" | "dismissed";

export type JobListItem = {
  id: string;
  source_id: string | null;
  external_id: string | null;
  canonical_url: string | null;
  title: string | null;
  company_name: string | null;
  location_text: string | null;
  country: string | null;
  work_arrangement: string | null;
  contract_type: string | null;
  seniority: string | null;
  status: JobStatus;
  published_at: string | null;
  first_seen_at: string;
  last_seen_at: string;
  created_at: string;
  updated_at: string;
};

export type JobDetail = JobListItem & {
  salary_min: number | null;
  salary_max: number | null;
  salary_currency: string | null;
  salary_period: string | null;
  language_requirements: string[];
  original_description: string;
  description_hash: string;
  source_metadata: Record<string, unknown>;
  dismiss_reason: string | null;
};

export type JobCollection = {
  items: JobListItem[];
  total: number;
  skip: number;
  limit: number;
};

export type JobImportPayload = {
  url?: string;
  text?: string;
  title?: string;
  company_name?: string;
  location_text?: string;
  country?: string;
};

export type JobImportResponse = {
  created: boolean;
  job: JobDetail;
};
