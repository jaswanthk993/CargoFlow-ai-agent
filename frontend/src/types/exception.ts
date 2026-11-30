export type ExceptionSeverity = 'low' | 'medium' | 'high' | 'critical';

export type ExceptionStatus =
  | 'open'
  | 'investigating'
  | 'plan_pending'
  | 'in_progress'
  | 'verification_pending'
  | 'resolved'
  | 'dismissed';

export interface ExceptionItem {
  id: string;
  shipment_id: string;
  organization_id: string;
  exception_type: string;
  severity: ExceptionSeverity | string;
  title: string;
  description: string;
  status: ExceptionStatus | string;
  supporting_evidence: Record<string, unknown>[];
  recommended_next_action: string | null;
  detected_at: string;
  resolved_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ExceptionListResponse {
  items: ExceptionItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface ValidationReport {
  shipment_id: string;
  documents_checked: number;
  discrepancies_found: number;
  discrepancies: {
    exception_type: string;
    severity: string;
    title: string;
    description: string;
    recommended_next_action: string;
    supporting_evidence: Record<string, unknown>[];
  }[];
  created_exceptions: ExceptionItem[];
}
