export type DocumentType =
  | "base_cv"
  | "tailored_cv"
  | "cover_letter"
  | "portfolio"
  | "other";

export type ApprovalStatus = "uploaded" | "draft" | "approved" | "rejected";

export type DocumentClaim = {
  id: string;
  document_id: string;
  claim_text: string;
  claim_kind: string;
  evidence_id: string | null;
  evidence_ref_type: string | null;
  evidence_ref_id: string | null;
  validation_status: "supported" | "unsupported";
  created_at: string;
};

export type DocumentListItem = {
  id: string;
  candidate_id: string;
  job_id: string | null;
  family_id: string;
  document_type: DocumentType;
  title: string;
  mime_type: string;
  original_filename: string | null;
  size_bytes: number;
  version: number;
  generated_by_ai: boolean;
  approval_status: ApprovalStatus;
  generation_run_id: string | null;
  created_at: string;
  unsupported_claim_count: number;
  submitted_externally: boolean;
};

export type DocumentDetail = DocumentListItem & {
  body_text: string | null;
  extracted_text: string | null;
  claims: DocumentClaim[];
};

export type DocumentCollection = {
  items: DocumentListItem[];
  total: number;
  skip: number;
  limit: number;
};

export type GenerationAccepted = {
  run_id: string;
  job_id: string;
  status: string;
  submitted_externally: boolean;
};

export type GenerationRun = {
  id: string;
  job_id: string;
  status: string;
  provider: string | null;
  output_document_ids: string[];
  submitted_externally: boolean;
  error_summary: string | null;
};
