import { api } from "./client";

export type PushStatus = {
  push_enabled: boolean;
  credentials_loaded: boolean;
  project_id: string | null;
  active_devices: number;
};

export type PushCampaign = {
  id: number;
  title: string;
  body: string;
  kind: string;
  audience: string;
  status: string;
  targeted_count: number;
  sent_count: number;
  failed_count: number;
  data: Record<string, unknown>;
  created_by_id: number | null;
  created_at: string;
  finished_at: string | null;
};

export async function fetchPushStatus() {
  const { data } = await api.get<PushStatus>("/api/admin/notifications/status");
  return data;
}

export async function listPushCampaigns() {
  const { data } = await api.get<PushCampaign[]>("/api/admin/notifications/campaigns");
  return data;
}

export async function sendBroadcast(payload: {
  title: string;
  body?: string;
  kind?: string;
  data?: Record<string, unknown>;
}) {
  const { data } = await api.post<PushCampaign>("/api/admin/notifications/broadcast", payload);
  return data;
}
