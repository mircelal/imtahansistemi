import { api } from "./client";

export type StorageSettings = {
  retention_enabled: boolean;
  retention_months: number;
  default_months: number;
};

export type ScanMonthStat = {
  year: number;
  month: number;
  session_count: number;
  result_count: number;
  bytes_total: number;
  object_count: number;
};

export type PurgeResult = {
  sessions: number;
  objects_deleted: number;
  bytes_deleted: number;
  dry_run: boolean;
};

export type StorageCapacity = {
  disk: {
    path: string;
    total_bytes: number;
    used_bytes: number;
    free_bytes: number;
    used_percent: number;
  };
  object_storage: {
    scans_bytes: number;
    scans_objects: number;
    other_uploads_bytes: number;
    other_uploads_objects: number;
    reports_bytes: number;
    reports_objects: number;
    sheets_bytes: number;
    sheets_objects: number;
    total_bytes: number;
    total_objects: number;
  };
};

export async function getStorageSettings() {
  const { data } = await api.get<StorageSettings>("/api/admin/settings/storage");
  return data;
}

export async function updateStorageSettings(payload: {
  retention_enabled: boolean;
  retention_months: number;
}) {
  const { data } = await api.put<StorageSettings>("/api/admin/settings/storage", payload);
  return data;
}

export async function getScanStorageStats() {
  const { data } = await api.get<ScanMonthStat[]>("/api/admin/storage/scans/stats");
  return data;
}

export async function getStorageCapacity() {
  const { data } = await api.get<StorageCapacity>("/api/admin/storage/capacity");
  return data;
}

export async function deleteScanMonth(year: number, month: number) {
  const { data } = await api.delete<PurgeResult>(
    `/api/admin/storage/scans/months/${year}/${month}`,
    { params: { confirm: true } }
  );
  return data;
}

export async function purgeExpiredScans(dryRun = false) {
  const { data } = await api.post<PurgeResult>("/api/admin/storage/scans/purge-now", null, {
    params: { dry_run: dryRun }
  });
  return data;
}

export function formatBytes(n: number): string {
  if (!n || n <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let v = n;
  let i = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i += 1;
  }
  return `${v < 10 && i > 0 ? v.toFixed(1) : Math.round(v)} ${units[i]}`;
}

export const RETENTION_MONTH_OPTIONS = [
  { value: 1, label: "1 ay" },
  { value: 3, label: "3 ay" },
  { value: 6, label: "6 ay" },
  { value: 12, label: "12 ay (tövsiyə)" },
  { value: 24, label: "24 ay" },
  { value: 36, label: "36 ay" },
  { value: 60, label: "60 ay" },
  { value: 0, label: "Söndürülüb (yalnız əl ilə)" }
] as const;

export function monthLabelAz(month: number): string {
  const names = [
    "",
    "Yanvar",
    "Fevral",
    "Mart",
    "Aprel",
    "May",
    "İyun",
    "İyul",
    "Avqust",
    "Sentyabr",
    "Oktyabr",
    "Noyabr",
    "Dekabr"
  ];
  return names[month] ?? String(month);
}
