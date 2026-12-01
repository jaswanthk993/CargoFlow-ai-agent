export type TransportMode = 'ocean' | 'air' | 'road' | 'rail';

export type ShipmentStatus =
  | 'planned'
  | 'in_transit'
  | 'delayed'
  | 'customs_hold'
  | 'delivered'
  | 'cancelled';

export interface Shipment {
  id: string;
  organization_id: string;
  shipment_reference: string;
  customer_reference: string | null;
  origin: string;
  destination: string;
  carrier_name: string | null;
  transport_mode: TransportMode | string;
  expected_departure: string | null;
  expected_arrival: string | null;
  actual_departure: string | null;
  actual_arrival: string | null;
  status: ShipmentStatus | string;
  created_at: string;
  updated_at: string;
}

export interface ShipmentListResponse {
  items: Shipment[];
  total: number;
  page: number;
  page_size: number;
}

export interface ShipmentCreateInput {
  shipment_reference: string;
  customer_reference?: string | null;
  origin: string;
  destination: string;
  carrier_name?: string | null;
  transport_mode: TransportMode;
  expected_departure?: string | null;
  expected_arrival?: string | null;
  status?: ShipmentStatus;
}

export interface ShipmentUpdateInput {
  customer_reference?: string | null;
  origin?: string;
  destination?: string;
  carrier_name?: string | null;
  transport_mode?: TransportMode;
  expected_departure?: string | null;
  expected_arrival?: string | null;
  actual_departure?: string | null;
  actual_arrival?: string | null;
  status?: ShipmentStatus;
}

export interface ShipmentEvent {
  id: string;
  shipment_id: string;
  organization_id: string;
  event_type: string;
  title: string;
  description: string | null;
  location: string | null;
  event_time: string;
  source: string;
  event_metadata: Record<string, unknown>;
  created_at: string;
}

export interface ShipmentEventCreateInput {
  event_type: string;
  title: string;
  description?: string | null;
  location?: string | null;
  source?: string;
  new_expected_arrival?: string | null;
  new_status?: ShipmentStatus | null;
}

export interface DashboardSummary {
  total_shipments: number;
  active_shipments: number;
  delayed_shipments: number;
  delivered_shipments: number;
  open_exceptions: number;
  critical_exceptions: number;
  pending_approvals: number;
  resolved_exceptions_recent: number;
}

export interface ActivityFeedItem {
  id: string;
  actor_type: string;
  actor_id: string;
  event_type: string;
  entity_type: string;
  entity_id: string;
  event_payload: Record<string, unknown>;
  created_at: string;
}

export interface OperationalAnalytics {
  exceptions_by_severity: Record<string, number>;
  exceptions_by_status: Record<string, number>;
  exceptions_by_category: Array<{ category: string; count: number }>;
  agent_runs_total: number;
  agent_runs_succeeded: number;
  agent_runs_failed: number;
  avg_agent_latency_ms: number;
  corrective_actions_total: number;
  corrective_actions_completed: number;
  corrective_action_completion_rate: number;
  approvals_total: number;
  approvals_pending: number;
  approvals_approved: number;
  approvals_rejected: number;
  avg_resolution_hours: number | null;
  failed_verification_attempts?: number;
  resolution_success_rate?: number;
  document_discrepancy_rate?: number;
  human_intervention_rate?: number;
  financial_impact?: {
    measured_invoice_exposure_usd: number | null;
    estimated_potential_loss_usd: number | null;
    estimated_savings_usd: number | null;
    has_measured_values: boolean;
    basis_note: string;
  } | null;
}
