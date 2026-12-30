import { api } from "./client";

export type Region = {
  id: number;
  name: string;
  slug: string;
  sort_order: number;
  is_active: boolean;
  latitude?: number | null;
  longitude?: number | null;
};

export type Area = {
  id: number;
  region_id: number;
  name: string;
  slug: string;
  sort_order: number;
  is_active: boolean;
};

export async function listRegions() {
  const { data } = await api.get<Region[]>("/api/regions");
  return data;
}

export async function listAreas(regionId: number) {
  const { data } = await api.get<Area[]>(`/api/regions/${regionId}/areas`);
  return data;
}
