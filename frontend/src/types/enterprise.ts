export interface AutomationPolicy {
  id: string;
  organization_id: string;
  delay_threshold_days: number;
  quantity_tolerance_pct: number;
  weight_tolerance_pct: number;
  sla_target_hours: number;
  auto_investigate_on_exception: boolean;
  require_human_approval_for_plans: boolean;
  require_human_approval_for_comms: boolean;
  custom_workflow_steps: string[];
  updated_at: string;
}

export interface EnterpriseAnalytics {
  sla_target_hours: number;
  sla_compliant_count: number;
  sla_resolved_total: number;
  sla_compliance_rate: number;
  open_sla_breaches: number;
  shipments_by_mode: Record<string, number>;
  total_users: number;
  active_users: number;
}
