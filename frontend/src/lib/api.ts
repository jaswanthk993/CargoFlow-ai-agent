import type {
  AgentRunItem,
  AgentRunListResponse,
  WorkflowItem,
  WorkflowListResponse,
} from '@/types/agent';
import type { HealthResponse, LoginResponse, User } from '@/types/auth';
import type {
  CarrierSyncResult,
  IntegrationEndpoint,
  IntegrationEndpointCreated,
  SSOConfig,
  WebhookEventItem,
} from '@/types/integration';
import type {
  DocumentDetail,
  DocumentItem,
  DocumentListResponse,
  ExtractedField,
} from '@/types/document';
import type {
  AutomationPolicy,
  EnterpriseAnalytics,
} from '@/types/enterprise';
import type {
  ExceptionItem,
  ExceptionListResponse,
  ValidationReport,
} from '@/types/exception';
import type {
  BackgroundJobItem,
  BackgroundJobListResponse,
  WorkerHealth,
} from '@/types/job';
import type {
  MarkAllReadResponse,
  NotificationItem,
  UnreadCountResponse,
} from '@/types/notification';
import type {
  ApprovalItem,
  AuditEventItem,
  CommunicationDraft,
  CorrectiveAction,
  Investigation,
  ResolutionPlan,
  VerificationResult,
} from '@/types/resolution';
import type {
  ActivityFeedItem,
  DashboardSummary,
  OperationalAnalytics,
  Shipment,
  ShipmentCreateInput,
  ShipmentEvent,
  ShipmentEventCreateInput,
  ShipmentListResponse,
  ShipmentUpdateInput,
} from '@/types/shipment';

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? '/api/v1';
const TOKEN_STORAGE_KEY = 'cargoflow_access_token';

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code = 'api_error') {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers);
  if (!headers.has('Content-Type') && !(init.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json');
  }
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
  });

  if (!response.ok) {
    if (response.status === 401 && path !== '/auth/login') {
      setStoredToken(null);
      window.dispatchEvent(new CustomEvent('cargoflow:unauthorized'));
    }
    let message = `Request failed with status ${response.status}`;
    let code = 'api_error';
    try {
      const payload = (await response.json()) as {
        error?: {
          message?: string;
          code?: string;
          details?: Array<{ loc?: Array<string | number>; msg?: string }>;
        };
        detail?: string;
      };
      if (payload.error?.message) {
        message = payload.error.message;
        code = payload.error.code ?? code;
        if (Array.isArray(payload.error.details) && payload.error.details.length > 0) {
          const detailText = payload.error.details
            .map((d) => {
              const field = d.loc ? d.loc.filter((p) => p !== 'body').join('.') : '';
              return field ? `${field}: ${d.msg ?? 'invalid'}` : d.msg ?? 'invalid';
            })
            .join('; ');
          if (detailText) {
            message = `${message} (${detailText})`;
          }
        }
      } else if (payload.detail) {
        message = payload.detail;
      }
    } catch {
      // keep fallback message when body is non-JSON
    }
    throw new ApiError(message, response.status, code);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export const authApi = {
  login: (email: string, password: string) =>
    apiRequest<LoginResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  logout: () =>
    apiRequest<{ message: string }>('/auth/logout', {
      method: 'POST',
    }),
  me: () => apiRequest<User>('/auth/me'),
  health: () => apiRequest<HealthResponse>('/health'),
  ssoConfig: () => apiRequest<SSOConfig>('/auth/sso/config'),
};

export interface ShipmentQueryParams {
  search?: string;
  status?: string;
  transport_mode?: string;
  page?: number;
  page_size?: number;
}

export const shipmentsApi = {
  list: (params: ShipmentQueryParams = {}) => {
    const query = new URLSearchParams();
    if (params.search) query.set('search', params.search);
    if (params.status) query.set('status', params.status);
    if (params.transport_mode) query.set('transport_mode', params.transport_mode);
    if (params.page) query.set('page', String(params.page));
    if (params.page_size) query.set('page_size', String(params.page_size));
    const qs = query.toString();
    return apiRequest<ShipmentListResponse>(`/shipments${qs ? `?${qs}` : ''}`);
  },
  get: (id: string) => apiRequest<Shipment>(`/shipments/${id}`),
  create: (payload: ShipmentCreateInput) =>
    apiRequest<Shipment>('/shipments', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  update: (id: string, payload: ShipmentUpdateInput) =>
    apiRequest<Shipment>(`/shipments/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  timeline: (id: string) => apiRequest<ShipmentEvent[]>(`/shipments/${id}/timeline`),
  addEvent: (id: string, payload: ShipmentEventCreateInput) =>
    apiRequest<ShipmentEvent>(`/shipments/${id}/events`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
};

export const dashboardApi = {
  summary: () => apiRequest<DashboardSummary>('/dashboard/summary'),
  activity: (limit = 15) => apiRequest<ActivityFeedItem[]>(`/dashboard/activity?limit=${limit}`),
  analytics: () => apiRequest<OperationalAnalytics>('/dashboard/analytics'),
};

export const documentsApi = {
  list: (params: { shipment_id?: string; document_type?: string; page?: number } = {}) => {
    const query = new URLSearchParams();
    if (params.shipment_id) query.set('shipment_id', params.shipment_id);
    if (params.document_type) query.set('document_type', params.document_type);
    if (params.page) query.set('page', String(params.page));
    const qs = query.toString();
    return apiRequest<DocumentListResponse>(`/documents${qs ? `?${qs}` : ''}`);
  },
  listForShipment: (shipmentId: string) =>
    apiRequest<DocumentItem[]>(`/shipments/${shipmentId}/documents`),
  get: (documentId: string) => apiRequest<DocumentDetail>(`/documents/${documentId}`),
  uploadForShipment: (shipmentId: string, file: File, documentType?: string) => {
    const formData = new FormData();
    formData.append('file', file);
    if (documentType) formData.append('document_type', documentType);
    formData.append('auto_process', 'true');
    return apiRequest<DocumentDetail>(`/shipments/${shipmentId}/documents`, {
      method: 'POST',
      body: formData,
    });
  },
  reprocess: (documentId: string) =>
    apiRequest<DocumentDetail>(`/documents/${documentId}/process`, { method: 'POST' }),
  download: async (documentId: string, filename: string) => {
    const token = getStoredToken();
    const headers = new Headers();
    if (token) {
      headers.set('Authorization', `Bearer ${token}`);
    }
    const response = await fetch(`${API_BASE}/documents/${documentId}/download`, { headers });
    if (!response.ok) {
      if (response.status === 401) {
        setStoredToken(null);
        window.dispatchEvent(new CustomEvent('cargoflow:unauthorized'));
      }
      let message = `Download failed with status ${response.status}`;
      let code = 'download_error';
      try {
        const payload = (await response.json()) as {
          error?: { message?: string; code?: string };
          detail?: string;
        };
        if (payload.error?.message) {
          message = payload.error.message;
          code = payload.error.code ?? code;
        } else if (payload.detail) {
          message = payload.detail;
        }
      } catch {
        // keep fallback message when body is non-JSON
      }
      throw new ApiError(message, response.status, code);
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },
  reviewField: (
    documentId: string,
    fieldId: string,
    payload: { extracted_value?: string; normalized_value?: string; review_status: string }
  ) =>
    apiRequest<ExtractedField>(`/documents/${documentId}/fields/${fieldId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
};

export const exceptionsApi = {
  list: (params: { shipment_id?: string; status?: string; severity?: string; page?: number } = {}) => {
    const query = new URLSearchParams();
    if (params.shipment_id) query.set('shipment_id', params.shipment_id);
    if (params.status) query.set('status', params.status);
    if (params.severity) query.set('severity', params.severity);
    if (params.page) query.set('page', String(params.page));
    const qs = query.toString();
    return apiRequest<ExceptionListResponse>(`/exceptions${qs ? `?${qs}` : ''}`);
  },
  get: (id: string) => apiRequest<ExceptionItem>(`/exceptions/${id}`),
  validateShipment: (shipmentId: string) =>
    apiRequest<ValidationReport>(`/shipments/${shipmentId}/validate`, { method: 'POST' }),
  monitorShipment: (shipmentId: string) =>
    apiRequest<ExceptionItem[]>(`/shipments/${shipmentId}/monitor`, { method: 'POST' }),
};

export const agentsApi = {
  listRuns: (workflowId?: string) =>
    apiRequest<AgentRunListResponse>(
      `/agents/runs${workflowId ? `?workflow_id=${encodeURIComponent(workflowId)}` : ''}`
    ),
  getRun: (runId: string) => apiRequest<AgentRunItem>(`/agents/runs/${runId}`),
  listWorkflows: (shipmentId?: string) =>
    apiRequest<WorkflowListResponse>(
      `/workflows${shipmentId ? `?shipment_id=${encodeURIComponent(shipmentId)}` : ''}`
    ),
  startDiscrepancyWorkflow: (shipmentId: string) =>
    apiRequest<WorkflowItem>('/workflows/discrepancy', {
      method: 'POST',
      body: JSON.stringify({ shipment_id: shipmentId }),
    }),
};

export const resolutionsApi = {
  investigate: (exceptionId: string) =>
    apiRequest<Investigation>(`/exceptions/${exceptionId}/investigate`, { method: 'POST' }),
  listInvestigations: (exceptionId: string) =>
    apiRequest<Investigation[]>(`/exceptions/${exceptionId}/investigations`),
  generatePlan: (exceptionId: string) =>
    apiRequest<ResolutionPlan>(`/exceptions/${exceptionId}/resolution-plan`, { method: 'POST' }),
  coordinate: (exceptionId: string) =>
    apiRequest<ResolutionPlan>(`/exceptions/${exceptionId}/coordinate`, { method: 'POST' }),
  listPlans: (exceptionId: string) =>
    apiRequest<ResolutionPlan[]>(`/exceptions/${exceptionId}/plans`),
  draftCommunication: (exceptionId: string, channel: string, recipient?: string) =>
    apiRequest<CommunicationDraft>(`/exceptions/${exceptionId}/communications/draft`, {
      method: 'POST',
      body: JSON.stringify({ channel, recipient: recipient || null }),
    }),
  listCommunications: (exceptionId: string) =>
    apiRequest<CommunicationDraft[]>(`/exceptions/${exceptionId}/communications`),
  editCommunication: (
    draftId: string,
    payload: { recipient?: string; subject?: string; body?: string }
  ) =>
    apiRequest<CommunicationDraft>(`/communications/${draftId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  listApprovals: (status?: string) =>
    apiRequest<ApprovalItem[]>(`/approvals${status ? `?status=${encodeURIComponent(status)}` : ''}`),
  approve: (approvalId: string, comments?: string) =>
    apiRequest<ApprovalItem>(`/approvals/${approvalId}/approve`, {
      method: 'POST',
      body: JSON.stringify({ comments: comments || null }),
    }),
  reject: (approvalId: string, comments?: string) =>
    apiRequest<ApprovalItem>(`/approvals/${approvalId}/reject`, {
      method: 'POST',
      body: JSON.stringify({ comments: comments || null }),
    }),
  listActions: (params: { exception_id?: string; status?: string } = {}) => {
    const query = new URLSearchParams();
    if (params.exception_id) query.set('exception_id', params.exception_id);
    if (params.status) query.set('status', params.status);
    const qs = query.toString();
    return apiRequest<CorrectiveAction[]>(`/actions${qs ? `?${qs}` : ''}`);
  },
  updateAction: (actionId: string, payload: { status?: string; assigned_to?: string }) =>
    apiRequest<CorrectiveAction>(`/actions/${actionId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  attachActionEvidence: (actionId: string, note: string, documentId?: string) =>
    apiRequest<CorrectiveAction>(`/actions/${actionId}/evidence`, {
      method: 'POST',
      body: JSON.stringify({ note, document_id: documentId || null }),
    }),
  executeAction: (actionId: string) =>
    apiRequest<CorrectiveAction>(`/actions/${actionId}/execute`, { method: 'POST' }),
  verifyException: (exceptionId: string) =>
    apiRequest<VerificationResult>(`/exceptions/${exceptionId}/verify`, { method: 'POST' }),
  listAuditEvents: (
    params: { event_type?: string; entity_type?: string; actor_type?: string; limit?: number } = {}
  ) => {
    const query = new URLSearchParams();
    if (params.event_type) query.set('event_type', params.event_type);
    if (params.entity_type) query.set('entity_type', params.entity_type);
    if (params.actor_type) query.set('actor_type', params.actor_type);
    if (params.limit) query.set('limit', String(params.limit));
    const qs = query.toString();
    return apiRequest<AuditEventItem[]>(`/audit-events${qs ? `?${qs}` : ''}`);
  },
};

export const jobsApi = {
  list: (params: { status?: string; entity_id?: string } = {}) => {
    const query = new URLSearchParams();
    if (params.status) query.set('status', params.status);
    if (params.entity_id) query.set('entity_id', params.entity_id);
    const qs = query.toString();
    return apiRequest<BackgroundJobListResponse>(`/jobs${qs ? `?${qs}` : ''}`);
  },
  get: (jobId: string) => apiRequest<BackgroundJobItem>(`/jobs/${jobId}`),
  retry: (jobId: string) => apiRequest<BackgroundJobItem>(`/jobs/${jobId}/retry`, { method: 'POST' }),
  workerHealth: () => apiRequest<WorkerHealth>('/jobs/worker-health'),
};

export const notificationsApi = {
  list: (unreadOnly = false, limit = 25) =>
    apiRequest<NotificationItem[]>(`/notifications?unread_only=${unreadOnly}&limit=${limit}`),
  unreadCount: () => apiRequest<UnreadCountResponse>('/notifications/unread-count'),
  markRead: (notificationId: string) =>
    apiRequest<NotificationItem>(`/notifications/${notificationId}/read`, { method: 'POST' }),
  markAllRead: () => apiRequest<MarkAllReadResponse>('/notifications/read-all', { method: 'POST' }),
};

export const integrationsApi = {
  listEndpoints: () => apiRequest<IntegrationEndpoint[]>('/integrations/endpoints'),
  createEndpoint: (payload: {
    name: string;
    provider_type: string;
    provider_name: string;
    base_url?: string | null;
  }) =>
    apiRequest<IntegrationEndpointCreated>('/integrations/endpoints', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  toggleEndpoint: (endpointId: string, isActive: boolean) =>
    apiRequest<IntegrationEndpoint>(`/integrations/endpoints/${endpointId}`, {
      method: 'PATCH',
      body: JSON.stringify({ is_active: isActive }),
    }),
  listWebhookEvents: (limit = 20) =>
    apiRequest<WebhookEventItem[]>(`/integrations/webhook-events?limit=${limit}`),
  syncCarrier: (shipmentId: string, providerName = 'maersk_edi_adapter') =>
    apiRequest<CarrierSyncResult>(
      `/integrations/sync-carrier/${shipmentId}?provider_name=${encodeURIComponent(providerName)}`,
      { method: 'POST' }
    ),
};

export const enterpriseApi = {
  getPolicy: () => apiRequest<AutomationPolicy>('/enterprise/policy'),
  updatePolicy: (payload: {
    delay_threshold_days: number;
    quantity_tolerance_pct: number;
    weight_tolerance_pct: number;
    sla_target_hours: number;
    auto_investigate_on_exception: boolean;
  }) =>
    apiRequest<AutomationPolicy>('/enterprise/policy', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  listUsers: () => apiRequest<User[]>('/enterprise/users'),
  createUser: (payload: {
    name: string;
    email: string;
    password: string;
    role: string;
  }) =>
    apiRequest<User>('/enterprise/users', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateUser: (userId: string, payload: { role?: string; is_active?: boolean }) =>
    apiRequest<User>(`/enterprise/users/${userId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  analytics: () => apiRequest<EnterpriseAnalytics>('/enterprise/analytics'),
};

export interface DemoStatusResponse {
  shipment_reference: string;
  exists: boolean;
  shipment_id: string | null;
  latest_exception_id: string | null;
  ai_provider: string;
  is_deterministic_mode: boolean;
  gemini_configured: boolean;
}

export interface DemoResetResponse {
  shipment_id: string;
  shipment_reference: string;
  workflow_id: string;
  exception_ids: string[];
  ai_provider: string;
  is_deterministic_mode: boolean;
  message: string;
}

export const demoApi = {
  status: () => apiRequest<DemoStatusResponse>('/demo/status'),
  reset: () => apiRequest<DemoResetResponse>('/demo/reset', { method: 'POST' }),
  submitCorrectedEvidence: () =>
    apiRequest<{
      shipment_id: string;
      corrected_document_id: string;
      updated_actions: number;
      message: string;
    }>('/demo/submit-corrected-evidence', { method: 'POST' }),
};
