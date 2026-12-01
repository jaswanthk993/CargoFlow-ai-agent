export interface IntegrationEndpoint {
  id: string;
  organization_id: string;
  name: string;
  provider_type: 'carrier' | 'tms' | 'erp' | 'webhook' | string;
  provider_name: string;
  base_url: string | null;
  secret_preview: string;
  is_active: boolean;
  config: Record<string, unknown>;
  last_event_at: string | null;
  created_at: string;
}

export interface IntegrationEndpointCreated extends IntegrationEndpoint {
  signing_secret: string;
}

export interface WebhookEventItem {
  id: string;
  organization_id: string;
  integration_id: string | null;
  provider: string;
  external_event_id: string;
  event_type: string;
  shipment_reference: string | null;
  status: string;
  error_message: string | null;
  processed_at: string | null;
  created_at: string;
}

export interface CarrierSyncResult {
  shipment_id: string;
  shipment_reference: string;
  provider: string;
  synced_status: string;
  event_recorded: boolean;
  message: string;
}

export interface SSOConfig {
  enabled: boolean;
  provider_name: string;
  authorize_url: string | null;
}
