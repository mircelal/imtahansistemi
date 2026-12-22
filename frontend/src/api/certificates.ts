import { api } from "./client";

export type Certificate = {
  id: number;
  code: string;
  program_id: number;
  course_id: number | null;
  student_id: number;
  student_name: string;
  grade_level: number | null;
  exam_id: number;
  exam_title: string;
  score: number | null;
  max_score: number | null;
  percent: number | null;
  rank: number | null;
  participants: number | null;
  tier: "gold" | "silver" | "bronze" | null;
  is_auto: boolean;
  status: "active" | "revoked";
  revoked_reason: string | null;
  issued_at: string;
  verify_token: string;
  program_name: string;
  issuer_name: string;
};

export type PublicCertificate = Pick<
  Certificate,
  | "code"
  | "student_name"
  | "grade_level"
  | "exam_title"
  | "score"
  | "max_score"
  | "percent"
  | "rank"
  | "participants"
  | "tier"
  | "status"
  | "revoked_reason"
  | "issued_at"
  | "program_name"
  | "issuer_name"
>;

export type RuleType = "percent" | "top_percent" | "top_n" | "medals" | "participation" | "manual";

export type CertificateProgram = {
  id: number;
  course_id: number | null;
  name: string;
  is_active: boolean;
  rule_type: RuleType;
  rule_value: number | null;
  title: string;
  subtitle: string | null;
  body_text: string | null;
  signer_name: string | null;
  signer_title: string | null;
  fields: string[];
  has_background: boolean;
  issued_count: number;
};

export type ProgramInput = Omit<CertificateProgram, "id" | "has_background" | "issued_count">;

export type CertificateScope = { course_id: number | null; name: string };
export type ExamOption = { id: number; title: string; participants: number };
export type CertificateCandidate = {
  student_id: number;
  student_name: string;
  score: number;
  max_score: number;
  percent: number;
  rank: number;
  participants: number;
  qualifies: boolean;
  certificate_id: number | null;
  certificate_status: "active" | "revoked" | null;
};

export const RULE_LABELS: Record<RuleType, string> = {
  percent: "Faiz həddi",
  top_percent: "İlk X% (mövqe)",
  top_n: "İlk N yer",
  medals: "1-ci, 2-ci, 3-cü yer (medal)",
  participation: "İştirak (hər kəs)",
  manual: "Yalnız əl ilə"
};

export const RULE_VALUE_LABEL: Partial<Record<RuleType, string>> = {
  percent: "Minimum faiz",
  top_percent: "Ən yaxşı neçə faiz",
  top_n: "Neçə yer"
};

export const FIELD_LABELS: Record<string, string> = {
  student_name: "Şagirdin adı",
  grade: "Sinif",
  exam: "İmtahanın adı",
  score: "Bal",
  percent: "Faiz",
  rank: "Yer (mövqe)",
  date: "Tarix",
  code: "Sertifikat nömrəsi",
  qr: "QR yoxlama kodu"
};

export const TIER_LABELS: Record<string, string> = { gold: "1-ci yer", silver: "2-ci yer", bronze: "3-cü yer" };

export function ruleSummary(p: Pick<CertificateProgram, "rule_type" | "rule_value">): string {
  const v = p.rule_value ?? 0;
  if (p.rule_type === "percent") return `${v}% və yuxarı`;
  if (p.rule_type === "top_percent") return `iştirakçıların ən yaxşı ${v}%-i`;
  if (p.rule_type === "top_n") return `ilk ${v} yer`;
  return RULE_LABELS[p.rule_type];
}

export function formatResult(
  c: Pick<Certificate, "score" | "max_score" | "percent"> & { rank?: number | null; participants?: number | null }
): string {
  const n = (v: number | null | undefined) => (v == null ? "—" : String(Math.round(v * 100) / 100));
  const parts = [`${n(c.score)} / ${n(c.max_score)} bal`, `${n(c.percent)}%`];
  if (c.rank) parts.push(`${c.rank}-ci yer${c.participants ? ` / ${c.participants}` : ""}`);
  return parts.join(" · ");
}

async function openPdf(url: string) {
  const w = window.open("", "_blank");
  const { data } = await api.get<Blob>(url, { responseType: "blob" });
  const blobUrl = URL.createObjectURL(new Blob([data], { type: "application/pdf" }));
  if (w) w.location.href = blobUrl;
  else window.location.assign(blobUrl);
}

export async function fetchMyCertificates() {
  const { data } = await api.get<Certificate[]>("/api/me/student/certificates");
  return data;
}

export const openMyCertificatePdf = (id: number) => openPdf(`/api/me/student/certificates/${id}/pdf`);

export async function fetchPublicCertificate(token: string) {
  const { data } = await api.get<PublicCertificate>(`/api/public/certificates/${encodeURIComponent(token)}`);
  return data;
}

export async function listScopes() {
  const { data } = await api.get<CertificateScope[]>("/api/certificates/scopes");
  return data;
}

export async function listPrograms(courseId: number | null) {
  const { data } = await api.get<CertificateProgram[]>("/api/certificates/programs", {
    params: courseId != null ? { course_id: courseId } : undefined
  });
  return data;
}

export async function saveProgram(id: number | null, payload: ProgramInput) {
  const { data } = id
    ? await api.put<CertificateProgram>(`/api/certificates/programs/${id}`, payload)
    : await api.post<CertificateProgram>("/api/certificates/programs", payload);
  return data;
}

export async function deleteProgram(id: number) {
  const { data } = await api.delete<{ message: string }>(`/api/certificates/programs/${id}`);
  return data;
}

export async function uploadProgramBackground(id: number, file: File) {
  const form = new FormData();
  form.append("file", file);
  const { data } = await api.post<CertificateProgram>(`/api/certificates/programs/${id}/background`, form);
  return data;
}

export async function deleteProgramBackground(id: number) {
  const { data } = await api.delete<CertificateProgram>(`/api/certificates/programs/${id}/background`);
  return data;
}

export const openProgramPreview = (id: number) => openPdf(`/api/certificates/programs/${id}/preview.pdf`);

export async function syncProgram(id: number) {
  const { data } = await api.post<{ created: number; updated: number; revoked: number }>(
    `/api/certificates/programs/${id}/sync`
  );
  return data;
}

export async function listProgramExams(id: number) {
  const { data } = await api.get<ExamOption[]>(`/api/certificates/programs/${id}/exams`);
  return data;
}

export async function listCandidates(programId: number, examId: number) {
  const { data } = await api.get<CertificateCandidate[]>(`/api/certificates/programs/${programId}/candidates`, {
    params: { exam_id: examId }
  });
  return data;
}

export async function issueCertificate(program_id: number, student_id: number, exam_id: number) {
  const { data } = await api.post<Certificate>("/api/certificates/issue", { program_id, student_id, exam_id });
  return data;
}

export async function listIssued(programId: number, params: { q?: string; status?: string }) {
  const { data } = await api.get<Certificate[]>("/api/certificates/issued", {
    params: { program_id: programId, ...params }
  });
  return data;
}

export async function revokeCertificate(id: number, reason?: string) {
  const { data } = await api.post<Certificate>(`/api/certificates/${id}/revoke`, { reason });
  return data;
}

export async function restoreCertificate(id: number) {
  const { data } = await api.post<Certificate>(`/api/certificates/${id}/restore`);
  return data;
}

export const openCertificatePdf = (id: number) => openPdf(`/api/certificates/${id}/pdf`);
