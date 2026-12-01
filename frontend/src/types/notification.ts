export interface NotificationItem {
  id: string;
  organization_id: string;
  user_id: string | null;
  target_role: string | null;
  notification_type: string;
  severity: 'info' | 'warning' | 'critical' | 'success' | string;
  title: string;
  message: string;
  entity_type: string;
  entity_id: string;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
}

export interface UnreadCountResponse {
  unread_count: number;
}

export interface MarkAllReadResponse {
  updated_count: number;
}
