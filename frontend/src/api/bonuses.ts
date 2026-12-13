import { api } from "./client";

export type BonusReward = {
  id: number;
  course_id: number | null;
  title: string;
  description: string | null;
  reward_type: string;
  payload: Record<string, unknown>;
  image_url: string | null;
  is_active: boolean;
  stock_limit: number | null;
  created_by_id: number | null;
  created_at: string;
  awarded_count: number;
};

export type BonusRule = {
  id: number;
  reward_id: number;
  course_id: number | null;
  name: string;
  is_active: boolean;
  trigger_type: string;
  conditions: Record<string, unknown>;
  created_at: string;
  reward_title: string | null;
};

export type StudentBonusAward = {
  id: number;
  student_id: number;
  reward_id: number;
  rule_id: number | null;
  source: string;
  status: string;
  awarded_by_id: number | null;
  note: string | null;
  fulfillment: Record<string, unknown>;
  exam_id: number | null;
  created_at: string;
  claimed_at: string | null;
  reward_title: string | null;
  reward_type: string | null;
  reward_description: string | null;
  reward_payload: Record<string, unknown>;
  reward_image_url: string | null;
};

export const REWARD_TYPE_LABELS: Record<string, string> = {
  certificate: "Sertifikat",
  free_ticket: "Pulsuz bilet",
  free_book: "Pulsuz kitab",
  free_pdf: "PDF material",
  privilege: "Xüsusi imtiyaz",
  other: "Digər"
};

export async function listBonusRewards(params?: { course_id?: number; active_only?: boolean }) {
  const { data } = await api.get<BonusReward[]>("/api/admin/bonuses/rewards", { params });
  return data;
}

export async function createBonusReward(payload: {
  title: string;
  description?: string | null;
  reward_type: string;
  course_id?: number | null;
  payload?: Record<string, unknown>;
  image_url?: string | null;
  is_active?: boolean;
  stock_limit?: number | null;
}) {
  const { data } = await api.post<BonusReward>("/api/admin/bonuses/rewards", payload);
  return data;
}

export async function updateBonusReward(
  id: number,
  payload: Partial<{
    title: string;
    description: string | null;
    reward_type: string;
    course_id: number | null;
    payload: Record<string, unknown>;
    image_url: string | null;
    is_active: boolean;
    stock_limit: number | null;
  }>
) {
  const { data } = await api.put<BonusReward>(`/api/admin/bonuses/rewards/${id}`, payload);
  return data;
}

export async function deleteBonusReward(id: number) {
  await api.delete(`/api/admin/bonuses/rewards/${id}`);
}

export async function listBonusRules(rewardId?: number) {
  const { data } = await api.get<BonusRule[]>("/api/admin/bonuses/rules", {
    params: rewardId ? { reward_id: rewardId } : undefined
  });
  return data;
}

export async function createBonusRule(payload: {
  reward_id: number;
  name: string;
  trigger_type: string;
  course_id?: number | null;
  conditions?: Record<string, unknown>;
  is_active?: boolean;
}) {
  const { data } = await api.post<BonusRule>("/api/admin/bonuses/rules", payload);
  return data;
}

export async function deleteBonusRule(id: number) {
  await api.delete(`/api/admin/bonuses/rules/${id}`);
}

export async function listAdminAwards(studentId?: number) {
  const { data } = await api.get<StudentBonusAward[]>("/api/admin/bonuses/awards", {
    params: studentId ? { student_id: studentId } : undefined
  });
  return data;
}

export async function manualAwardBonus(payload: {
  student_id: number;
  reward_id: number;
  note?: string | null;
  exam_id?: number | null;
}) {
  const { data } = await api.post<StudentBonusAward>("/api/admin/bonuses/awards", payload);
  return data;
}

export async function updateAwardStatus(id: number, status: string) {
  const { data } = await api.patch<StudentBonusAward>(`/api/admin/bonuses/awards/${id}`, { status });
  return data;
}

export async function fetchMyBonuses() {
  const { data } = await api.get<StudentBonusAward[]>("/api/me/student/bonuses");
  return data;
}

export async function claimMyBonus(awardId: number) {
  const { data } = await api.post<StudentBonusAward>(`/api/me/student/bonuses/${awardId}/claim`);
  return data;
}
