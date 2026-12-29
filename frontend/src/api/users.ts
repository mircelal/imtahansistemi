import { api } from "./client";

export type AdminUser = {
  id: number;
  email: string;
  full_name: string;
  role: string;
  linked_student_id?: number | null;
  created_at: string;
};

export async function listUsers() {
  const { data } = await api.get<AdminUser[]>("/api/users/");
  return data;
}

export async function createAdminUser(payload: {
  email: string;
  full_name: string;
  password: string;
  role: "admin" | "operator" | "teacher" | "student";
  linked_student_id?: number;
}) {
  const { data } = await api.post<AdminUser>("/api/users/", payload);
  return data;
}

export async function deleteUser(userId: number) {
  await api.delete(`/api/users/${userId}`);
}

export async function setUserPassword(userId: number, password: string) {
  await api.post(`/api/users/${userId}/password`, { password });
}

export async function uploadUserAvatar(userId: number, file: File) {
  const form = new FormData();
  form.append("file", file);
  await api.post(`/api/users/${userId}/avatar`, form);
}

export type UserActivityCategory = "auth" | "sale" | "checkin" | "scan" | "booklet" | "exam";

export type UserActivityItem = {
  id: string;
  created_at: string;
  category: UserActivityCategory;
  title: string;
  detail: string;
  user_id?: number | null;
  user_name?: string | null;
  user_role?: string | null;
  course_name?: string | null;
  ip_address?: string | null;
};

export async function listUsersActivity(params?: {
  user_id?: number;
  category?: UserActivityCategory;
  date_from?: string;
  date_to?: string;
  limit?: number;
}) {
  const { data } = await api.get<UserActivityItem[]>("/api/users/activity", { params });
  return data;
}
