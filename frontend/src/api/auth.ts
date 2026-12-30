import { api } from "./client";

export type LoginPayload = {
  email?: string;
  fin_code?: string;
  password: string;
};

export type BootstrapPayload = {
  email: string;
  full_name: string;
  password: string;
};

export async function login(payload: LoginPayload) {
  const { data } = await api.post<{ access_token: string; token_type: string }>("/api/auth/login", payload);
  return data;
}

export async function changePassword(payload: { current_password: string; new_password: string }) {
  const { data } = await api.post<{ message: string }>("/api/auth/change-password", payload);
  return data;
}

export async function me() {
  const { data } = await api.get<{
    id: number;
    email: string;
    full_name: string;
    role: string;
    phone?: string | null;
    fin_code?: string | null;
    linked_student_id?: number | null;
  }>("/api/auth/me");
  return data;
}

export async function updateMe(payload: { full_name: string; email: string; phone?: string | null }) {
  const { data } = await api.patch<{
    id: number;
    email: string;
    full_name: string;
    role: string;
    phone?: string | null;
    linked_student_id?: number | null;
  }>("/api/auth/me", payload);
  return data;
}

export async function bootstrapAdmin(payload: BootstrapPayload) {
  const { data } = await api.post<{ id: number; email: string; full_name: string; role: string }>(
    "/api/auth/bootstrap-admin",
    payload
  );
  return data;
}

export async function bootstrapStatus() {
  const { data } = await api.get<{ needs_bootstrap: boolean }>("/api/auth/bootstrap-status");
  return data;
}

export type StudentRegisterPayload = {
  fin_code: string;
  email?: string;
  full_name: string;
  grade_level: number;
  language_section: "az" | "rus";
  preferred_region_id?: number;
  preferred_area_id?: number;
};

export async function registerStudent(payload: StudentRegisterPayload) {
  const { data } = await api.post<{ access_token: string; token_type: string; student_number?: string }>(
    "/api/auth/register-student",
    payload
  );
  return data;
}

export type OperatorUser = { id: number; email: string; full_name: string; role: string };

export async function listOperators() {
  const { data } = await api.get<OperatorUser[]>("/api/auth/operators");
  return data;
}
