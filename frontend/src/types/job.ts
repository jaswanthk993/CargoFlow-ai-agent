export interface BackgroundJobItem {
  id: string;
  organization_id: string;
  job_type: string;
  status: string;
  idempotency_key: string | null;
  correlation_id: string | null;
  entity_type: string;
  entity_id: string;
  payload: Record<string, unknown>;
  result: Record<string, unknown> | null;
  error_message: string | null;
  attempts: number;
  max_retries: number;
  next_run_at: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface BackgroundJobListResponse {
  items: BackgroundJobItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface WorkerHealth {
  mode: string;
  worker_alive: boolean;
  heartbeat_timestamp: string | null;
  queued_count: number;
  processing_count: number;
  failed_count: number;
  dead_letter_count: number;
}
