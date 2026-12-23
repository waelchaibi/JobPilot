export type ApplicationStatus =
  | "shortlisted"
  | "preparing"
  | "ready_for_review"
  | "applied"
  | "screening"
  | "interview"
  | "assessment"
  | "offer"
  | "rejected"
  | "withdrawn"
  | "archived";

export type ApplicationRecord = {
  id: string;
  job_id: string;
  candidate_id: string;
  status: ApplicationStatus;
  applied_at: string | null;
  next_follow_up_at: string | null;
  last_activity_at: string;
  notes: string | null;
  submitted_externally: boolean;
  created_at: string;
  updated_at: string;
  title: string | null;
  company_name: string | null;
  job_status: string | null;
  allowed_next_statuses: ApplicationStatus[];
  pipeline_disclaimer: string;
};

export type ApplicationCollection = {
  items: ApplicationRecord[];
  total: number;
  skip: number;
  limit: number;
};

export type ApplicationEvent = {
  id: string;
  application_id: string;
  event_type: string;
  description: string;
  event_at: string;
  metadata: Record<string, unknown>;
  created_at: string;
};

export type ApplicationEventCollection = {
  items: ApplicationEvent[];
  total: number;
};

export type InterviewPrepAccepted = {
  run_id: string;
  application_id: string;
  job_id: string;
  status: string;
  submitted_externally: boolean;
  knows_interviewer_questions: boolean;
};

export type InterviewPrepPack = {
  technical_topics: string[];
  project_questions: string[];
  behavioural_questions: string[];
  system_design_scenarios: string[];
  questions_for_employer: string[];
  preparation_checklist: string[];
  disclaimer: string;
  knows_interviewer_questions: boolean;
};

export type InterviewPrepRun = {
  id: string;
  application_id: string;
  job_id: string;
  status: string;
  output_pack: InterviewPrepPack | null;
  knows_interviewer_questions: boolean;
  submitted_externally: boolean;
  error_summary: string | null;
  disclaimer: string;
};

export type NotificationRecord = {
  id: string;
  notification_type: string;
  title: string;
  message: string;
  related_entity_type: string | null;
  related_entity_id: string | null;
  read_at: string | null;
  created_at: string;
};

export type NotificationCollection = {
  items: NotificationRecord[];
  total: number;
  skip: number;
  limit: number;
};

export type WeeklyReport = {
  id: string;
  week_start: string;
  trigger_type: string;
  generated_at: string;
  score_is_hiring_probability: boolean;
  submitted_externally: boolean;
  payload: {
    week_start: string;
    week_end: string;
    jobs_discovered: number;
    jobs_shortlisted: number;
    current_matches: number;
    match_score_distribution: Record<string, number>;
    applications_total: number;
    applications_created: number;
    applications_by_status: Record<string, number>;
    applications_applied_or_later: number;
    outcomes: Record<string, number>;
    follow_ups_due: number;
    follow_ups_upcoming: number;
    observed_skill_demand: Array<{ name: string; count: number }>;
    score_disclaimer: string;
    score_is_hiring_probability: boolean;
    submitted_externally: boolean;
    learning_loop_note: string;
  };
};
