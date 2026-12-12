export type UserRole = "admin" | "preparer" | "reviewer";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
  client_ids?: number[];
}

export interface ClientGstin {
  id: number;
  client_id: number;
  gstin: string;
  state_code: string;
  state_name: string;
  registration_type: string;
  filing_frequency: string;
  is_primary: boolean;
  is_active: boolean;
  created_at: string;
}

export interface Client {
  id: number;
  legal_name: string;
  trade_name?: string | null;
  pan?: string | null;
  default_fy: string;
  notes?: string | null;
  is_demo: boolean;
  is_active: boolean;
  created_at: string;
  gstins: ClientGstin[];
}

export interface UploadedFile {
  id: number;
  client_id: number;
  gstin_id: number;
  return_type: string;
  financial_year: string;
  tax_period: string;
  original_filename: string;
  file_format: string;
  file_size_bytes: number;
  sha256_hash: string;
  status: string;
  is_duplicate_of_id?: number | null;
  parent_zip_file_id?: number | null;
  row_count: number;
  validation_errors_json: string[];
  processing_logs_json: string[];
  created_at: string;
}

export interface ReconciliationRun {
  id: number;
  client_id: number;
  gstin_id: number;
  financial_year: string;
  tax_period: string;
  run_number: number;
  run_type: string;
  rule_version_id?: number | null;
  config_snapshot_json: Record<string, any>;
  input_files_snapshot_json: Record<string, any>;
  summary_metrics_json: Record<string, any>;
  status: string;
  triggered_by?: number | null;
  signed_off_by?: number | null;
  signed_off_at?: string | null;
  created_at: string;
}

export interface ExceptionHistory {
  id: number;
  exception_id: number;
  actor_id?: number | null;
  from_status?: string | null;
  to_status: string;
  comment?: string | null;
  created_at: string;
}

export interface ExceptionItem {
  id: number;
  run_id: number;
  client_id: number;
  gstin_id: number;
  tax_period: string;
  module: string;
  category: string;
  risk_level: "HIGH" | "MEDIUM" | "LOW";
  title: string;
  reason: string;
  amount_diff: string;
  tax_diff: string;
  source_refs_json: Record<string, any>;
  status: string;
  assigned_to_id?: number | null;
  reviewer_comments?: string | null;
  created_at: string;
  updated_at: string;
  history: ExceptionHistory[];
}
