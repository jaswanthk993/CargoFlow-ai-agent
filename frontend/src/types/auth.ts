export interface Organization {
  id: string;
  name: string;
  organization_type: string;
}

export interface User {
  id: string;
  name: string;
  email: string;
  role: 'admin' | 'ops_manager' | 'coordinator' | 'customer' | string;
  organization_id: string;
  is_active: boolean;
  created_at: string;
  organization?: Organization | null;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface HealthResponse {
  status: string;
  app_name: string;
  environment: string;
  database_status: string;
  redis_status?: string;
  storage_backend?: string;
  malware_scanner_status?: string;
  ai_provider?: string;
}
