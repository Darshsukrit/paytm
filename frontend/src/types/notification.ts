export interface NotificationData {
  order_id?: string | null;
  amount?: string | null;
  verification_id?: string | null;
  [key: string]: unknown;
}

export interface NotificationResponse {
  id: string;
  merchant_id: string;
  user_id?: string | null;
  event_type: string;
  channel: string;
  title: string;
  body: string;
  data: NotificationData;
  status: string;
  attempts: number;
  max_attempts: number;
  last_attempt_at?: string | null;
  delivered_at?: string | null;
  failure_reason?: string | null;
  created_at: string;
  updated_at: string;
}

export interface NotificationListResponse {
  notifications: NotificationResponse[];
  total: number;
  limit: number;
  offset: number;
}
