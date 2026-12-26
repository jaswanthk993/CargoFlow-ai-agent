export interface Investigation {
  id: string;
  organization_id: string;
  exception_id: string;
  agent_run_id: string | null;
  summary: string;
  confirmed_facts: { statement: string; evidence_id: string }[];
  hypotheses: { statement: string; confidence: number; supporting_evidence_ids: string[] }[];
  missing_information: string[];
  evidence_references: string[];
  recommended_next_action: string | null;
  created_at: string;
}

export interface ResolutionPlan {
  id: string;
  organization_id: string;
  exception_id: string;
  investigation_id: string | null;
  plan_version: number;
  summary: string;
  recommended_actions: {
    title: string;
    description: string;
    responsible_stakeholder: string;
    priority: string;
    expected_completion_hours: number;
    rationale?: string | null;
    dependencies?: string[];
    risks?: string[];
    alternatives?: string[];
  }[];
  verification_criteria: string[];
  approval_status: string;
  created_at: string;
}

export interface CorrectiveAction {
  id: string;
  organization_id: string;
  exception_id: string;
  resolution_plan_id: string | null;
  title: string;
  description: string;
  assigned_to: string;
  priority: string;
  due_date: string | null;
  status: string;
  completion_evidence: {
    note: string;
    document_id: string | null;
    attached_by: string;
    attached_at: string;
  }[];
  completed_at: string | null;
  assigned_agent?: string | null;
  execution_status?: string;
  approval_reference?: string | null;
  input_evidence?: Record<string, unknown>[];
  output_evidence?: {
    agent_run_id?: string;
    agent_name?: string;
    is_simulated?: boolean;
    summary?: string;
    evidence_ids?: string[];
    executed_at?: string;
  }[];
  is_simulated?: boolean;
  executed_at?: string | null;
  error_details?: string | null;
  created_at: string;
  updated_at: string;
}

export interface CommunicationDraft {
  id: string;
  organization_id: string;
  exception_id: string;
  shipment_id: string;
  channel: string;
  recipient: string;
  subject: string;
  body: string;
  evidence_ids: string[];
  status: string;
  edited_by: string | null;
  sent_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ApprovalItem {
  id: string;
  organization_id: string;
  workflow_id: string | null;
  exception_id: string;
  resolution_plan_id: string | null;
  communication_draft_id: string | null;
  action_type: string;
  title: string;
  summary: string;
  requested_by: string;
  approved_by: string | null;
  status: string;
  comments: string | null;
  created_at: string;
  decided_at: string | null;
}

export interface VerificationResult {
  exception_id: string;
  verified: boolean;
  new_status: string;
  reason: string;
  remaining_discrepancies: string[];
  incomplete_actions: number;
  human_review_required: boolean;
  verified_at?: string | null;
  evidence_references?: string[];
  criteria_evaluated?: string[];
  criteria_passed?: string[];
  criteria_failed?: string[];
}

export interface AuditEventItem {
  id: string;
  organization_id: string;
  actor_type: string;
  actor_id: string;
  event_type: string;
  entity_type: string;
  entity_id: string;
  event_payload: Record<string, unknown>;
  created_at: string;
}
