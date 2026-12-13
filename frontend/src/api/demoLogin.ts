import { api } from "./client";

export type DemoLogin = {
  fin_code: string;
  password: string;
  full_name: string;
  note: string;
};

export async function getDemoLogin() {
  const { data } = await api.get<DemoLogin>("/api/public/demo-login");
  return data;
}
