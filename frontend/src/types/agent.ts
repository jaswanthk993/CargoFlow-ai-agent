export interface WorkflowItem {
  id: string;
  organization_id: string;
  shipment_id: string;
  exception_id: string | null;
  workflow_type: string;
  current_state: string;
  state_history: {
    from_state: string | null;
    to_state: string;
    reason: string;
    timestamp: string;
  }[];
  context_snapshot: Record<string, unknown>;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface AgentRunItem {
  id: string;
  organization_id: string;
  agent_name: string;
  workflow_id: string | null;
  shipment_id: string;
  exception_id: string | null;
  task: string;
  input_reference: Record<string, unknown>;
  output_reference: Record<string, unknown>;
  tool_calls: {
    tool_name: string;
    args: Record<string, string>;
    status: string;
    duration_ms: number;
    error?: string;
  }[];
  evidence_ids: string[];
  status: string;
  model_name: string | null;
  prompt_version: string | null;
  started_at: string;
  completed_at: string | null;
  error_message: string | null;
}

export interface AgentRunListResponse {
  items: AgentRunItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface WorkflowListResponse {
  items: WorkflowItem[];
  total: number;
  page: number;
  page_size: number;
}
