import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type ReactNode } from "react";
import axios from "axios";
import { useNavigate } from "react-router-dom";
import { me } from "../../api/auth";
import { createStudentLogin, listCourses } from "../../api/courses";
import { listAreas, listRegions } from "../../api/regions";
import type { StudentListRow } from "../../api/studentsAdmin";
import {
  adminStudentAvatarUrl,
  assignStudentCourse,
  createAdminStudentLogin,
  deleteAdminStudentLogin,
  deleteStudent,
  deleteStudentLogin,
  getAdminStudentProfile,
  getCourseStudentProfile,
  impersonateStudent,
  resetAdminStudentPassword,
  resetStudentPassword,
  updateAdminStudent
} from "../../api/studentsAdmin";
import { useAuthStore } from "../../store/authStore";
import Button from "../ui/Button";
import StudentResultsTable from "./StudentResultsTable";
import { formatDateTime } from "../../utils/dateFormat";

type Props = {
  row: StudentListRow;
  onClose: () => void;
  onUpdated: () => void;
};

function errMsg(e: unknown): string {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data as { detail?: string } | undefined;
    if (typeof d?.detail === "string") return d.detail;
  }
  return "Xəta baş verdi.";
}

function formatDt(iso: string | null | undefined) {
  return formatDateTime(iso);
}

type Tab = "info" | "results" | "stats" | "registrations";

const inputCls =
  "w-full min-h-11 rounded-[12px] border-0 bg-[#e8e8ed] px-3.5 text-[15px] text-[#1d1d1f] outline-none placeholder:text-[#8e8e93] focus:bg-white focus:ring-4 focus:ring-[#007aff]/20";

const studyFields: ["grade_level" | "language_section" | "foreign_language", string, [string, string][]][] = [
  ["grade_level", "Sinif", Array.from({ length: 11 }, (_, i) => [String(i + 1), `${i + 1} sinif`])],
  ["language_section", "Bölmə", [["az", "Azərbaycan"], ["rus", "Rus"]]],
  ["foreign_language", "Xarici dil", [["ingilis", "İngilis"], ["alman", "Alman"], ["fransiz", "Fransız"], ["rus", "Rus"]]]
];

export default function StudentDetailDrawer({ row, onClose, onUpdated }: Props) {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);
  const setToken = useAuthStore((s) => s.setToken);
  const setUser = useAuthStore((s) => s.setUser);
  const isAdmin = user?.role === "admin";
  const hasCourse = row.course_id != null && row.course_id > 0;
  const [tab, setTab] = useState<Tab>("info");
  const [loginEmail, setLoginEmail] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [resetPassword, setResetPassword] = useState("");
  const [assignCourseId, setAssignCourseId] = useState("");

  const [fullName, setFullName] = useState(row.full_name);
  const [studentNumber, setStudentNumber] = useState(row.student_number);
  const [email, setEmail] = useState("");
  const [finCode, setFinCode] = useState("");
  const [phone, setPhone] = useState("");
  const [schoolName, setSchoolName] = useState("");
  const [study, setStudy] = useState<Record<string, string>>({});
  const [bio, setBio] = useState("");
  const [regionId, setRegionId] = useState<number | "">("");
  const [areaId, setAreaId] = useState<number | "">("");
  const [editPassword, setEditPassword] = useState("");
  const [courseIdEdit, setCourseIdEdit] = useState<number | "">(row.course_id ?? "");

  const coursesQ = useQuery({
    queryKey: ["courses"],
    queryFn: listCourses,
    enabled: isAdmin
  });

  const regionsQ = useQuery({ queryKey: ["regions"], queryFn: listRegions });
  const areasQ = useQuery({
    queryKey: ["regions", regionId, "areas"],
    queryFn: () => listAreas(Number(regionId)),
    enabled: regionId !== ""
  });

  const profileQ = useQuery({
    queryKey: ["student-profile", row.course_id, row.id],
    queryFn: () =>
      hasCourse ? getCourseStudentProfile(row.course_id!, row.id) : getAdminStudentProfile(row.id)
  });

  useEffect(() => {
    const p = profileQ.data;
    if (!p) return;
    setFullName(p.student.full_name || row.full_name);
    setStudentNumber(p.student.student_number || row.student_number);
    setEmail(p.account.email?.includes("@students.local") ? "" : p.account.email || "");
    setFinCode(p.account.fin_code || row.fin_code || "");
    setPhone(p.account.phone || "");
    setSchoolName(p.account.school_name || "");
    setStudy({});
    setBio(p.account.bio || "");
    setRegionId(p.account.preferred_region_id ?? "");
    setAreaId(p.account.preferred_area_id ?? "");
    setCourseIdEdit(p.student.course_id ?? "");
  }, [profileQ.data, row]);

  const saveMut = useMutation({
    mutationFn: () =>
      updateAdminStudent(row.id, {
        full_name: fullName.trim(),
        student_number: studentNumber.trim(),
        email: email.trim() || null,
        fin_code: finCode.trim() || null,
        phone: phone.trim() || null,
        school_name: schoolName.trim() || null,
        ...Object.fromEntries(
          Object.entries(study).map(([k, v]) => [k, !v ? null : k === "grade_level" ? Number(v) : v])
        ),
        bio: bio.trim() || null,
        preferred_region_id: regionId === "" ? null : Number(regionId),
        preferred_area_id: areaId === "" ? null : Number(areaId),
        ...(editPassword.trim().length >= 6 ? { password: editPassword.trim() } : {}),
        ...(isAdmin && courseIdEdit !== "" ? { course_id: Number(courseIdEdit) } : {})
      }),
    onSuccess: async () => {
      setEditPassword("");
      await qc.invalidateQueries({ queryKey: ["student-profile", row.course_id, row.id] });
      onUpdated();
      profileQ.refetch();
    }
  });

  const createLoginMut = useMutation({
    mutationFn: () =>
      hasCourse
        ? createStudentLogin(row.course_id!, row.id, {
            email: loginEmail.trim(),
            password: loginPassword,
            full_name: fullName.trim() || row.full_name
          })
        : createAdminStudentLogin(row.id, {
            email: loginEmail.trim(),
            password: loginPassword,
            full_name: fullName.trim() || row.full_name
          }),
    onSuccess: () => {
      setLoginEmail("");
      setLoginPassword("");
      onUpdated();
      profileQ.refetch();
    }
  });

  const resetMut = useMutation({
    mutationFn: () =>
      hasCourse
        ? resetStudentPassword(row.course_id!, row.id, resetPassword)
        : resetAdminStudentPassword(row.id, resetPassword),
    onSuccess: () => {
      setResetPassword("");
      window.alert("Şifrə yeniləndi.");
    }
  });

  const deleteLoginMut = useMutation({
    mutationFn: () =>
      hasCourse ? deleteStudentLogin(row.course_id!, row.id) : deleteAdminStudentLogin(row.id),
    onSuccess: () => {
      onUpdated();
      profileQ.refetch();
    }
  });

  const deleteMut = useMutation({
    mutationFn: () => deleteStudent(row.course_id!, row.id),
    onSuccess: () => {
      onUpdated();
      onClose();
    }
  });

  const assignMut = useMutation({
    mutationFn: () => assignStudentCourse(row.id, Number(assignCourseId)),
    onSuccess: () => {
      onUpdated();
      onClose();
    }
  });

  const impersonateMut = useMutation({
    mutationFn: () => {
      const uid = row.login_user_id ?? profile?.account.user_id;
      if (!uid) throw new Error("Kabinet yoxdur");
      return impersonateStudent(uid);
    },
    onSuccess: async (data) => {
      setToken(data.access_token);
      const u = await me();
      setUser(u);
      navigate("/");
    }
  });

  const profile = profileQ.data;
  const tabs: { id: Tab; label: string }[] = [
    { id: "info", label: "Məlumat" },
    { id: "results", label: "Nəticələr" },
    { id: "stats", label: "Statistika" },
    { id: "registrations", label: "Qeydiyyatlar" }
  ];

  const regionName =
    regionsQ.data?.find((r) => r.id === profile?.account.preferred_region_id)?.name ?? null;
  const areaName = areasQ.data?.find((a) => a.id === profile?.account.preferred_area_id)?.name ?? null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/20" onClick={onClose}>
      <div
        className="flex h-full w-full max-w-2xl flex-col bg-[#f2f2f7] shadow-[0_8px_40px_rgb(0_0_0/0.12)]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between bg-white px-5 py-4 shadow-[0_1px_0_rgb(0_0_0/0.06)]">
          <div className="flex items-start gap-3">
            {profile?.account.has_avatar ? (
              <img
                src={`${adminStudentAvatarUrl(row.id)}?v=${profileQ.dataUpdatedAt}`}
                alt=""
                className="h-14 w-14 rounded-full object-cover"
              />
            ) : (
              <div className="flex h-14 w-14 items-center justify-center rounded-full bg-[#e8e8ed] text-[15px] font-semibold text-[#6e6e73]">
                {(fullName || "?").slice(0, 1).toUpperCase()}
              </div>
            )}
            <div>
              <p className="font-mono text-[13px] text-[#6e6e73]">{studentNumber || row.student_number}</p>
              <h2 className="text-[20px] font-semibold tracking-tight text-[#1d1d1f]">{fullName || row.full_name}</h2>
              <p className="text-[13px] text-[#6e6e73]">{row.course_name}</p>
            </div>
          </div>
          <button type="button" className="text-[15px] font-medium text-[#007aff]" onClick={onClose}>
            Bağla
          </button>
        </div>

        <div className="px-4 pt-3">
          <div className="flex gap-0.5 rounded-2xl bg-[#e8e8ed] p-1">
            {tabs.map((t) => (
              <button
                key={t.id}
                type="button"
                className={`min-h-9 min-w-0 flex-1 whitespace-nowrap rounded-[14px] px-2 text-center text-[13px] font-semibold sm:text-[15px] ${
                  tab === t.id ? "bg-white text-[#1d1d1f] shadow-[0_1px_2px_rgb(0_0_0/0.08)]" : "text-[#6e6e73]"
                }`}
                onClick={() => setTab(t.id)}
              >
                {t.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-4">
          {profileQ.isLoading ? (
            <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
          ) : profileQ.isError ? (
            <p className="text-[15px] text-[#d70015]">{errMsg(profileQ.error)}</p>
          ) : profile ? (
            <>
              {tab === "info" && (
                <div className="space-y-4">
                  <section className="space-y-3 rounded-[20px] bg-white p-5 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
                    <div className="flex items-center justify-between">
                      <h3 className="text-[17px] font-semibold text-[#1d1d1f]">Profil</h3>
                      {row.has_login ? (
                        <span className="inline-flex rounded-full bg-[#e8f8ee] px-2 py-0.5 text-[12px] font-medium text-[#248a3d]">
                          Kabinet aktiv
                        </span>
                      ) : (
                        <span className="inline-flex rounded-full bg-[#e8e8ed] px-2 py-0.5 text-[12px] font-medium text-[#6e6e73]">
                          Kabinet yoxdur
                        </span>
                      )}
                    </div>
                    <p className="text-[13px] text-[#6e6e73]">
                      Bu sahələr mobil tətbiq profili ilə uyğundur. Dəyişikliklər dərhal DB-yə yazılır.
                    </p>

                    <div className="grid gap-3 sm:grid-cols-2">
                      <Field label="Ad, soyad">
                        <input className={inputCls} value={fullName} onChange={(e) => setFullName(e.target.value)} />
                      </Field>
                      <Field label="Şagird kodu (6 rəqəm)">
                        <input
                          className={inputCls}
                          value={studentNumber}
                          onChange={(e) => setStudentNumber(e.target.value)}
                          maxLength={6}
                        />
                      </Field>
                      <Field label="FIN">
                        <input
                          className={inputCls}
                          value={finCode}
                          onChange={(e) => setFinCode(e.target.value.toUpperCase())}
                          maxLength={7}
                          placeholder="7 simvol"
                        />
                      </Field>
                      <Field label="E-poçt">
                        <input
                          type="email"
                          className={inputCls}
                          value={email}
                          onChange={(e) => setEmail(e.target.value)}
                          placeholder="kabinet@…"
                        />
                      </Field>
                      <Field label="Telefon">
                        <input
                          className={inputCls}
                          value={phone}
                          onChange={(e) => setPhone(e.target.value)}
                          placeholder="+994…"
                        />
                      </Field>
                      <Field label="Məktəb">
                        <input
                          className={inputCls}
                          value={schoolName}
                          onChange={(e) => setSchoolName(e.target.value)}
                        />
                      </Field>
                      <div className="grid gap-3 sm:col-span-2 sm:grid-cols-3">
                        {studyFields.map(([key, label, options]) => (
                          <Field key={key} label={label}>
                            <select
                              aria-label={label}
                              className={inputCls}
                              value={study[key] ?? String(profile.student[key] ?? "")}
                              onChange={(e) => setStudy({ ...study, [key]: e.target.value })}
                            >
                              <option value="">Seçilməyib</option>
                              {options.map(([v, t]) => (
                                <option key={v} value={v}>{t}</option>
                              ))}
                            </select>
                          </Field>
                        ))}
                      </div>
                      <Field label="Haqqında" className="sm:col-span-2">
                        <textarea
                          className={`${inputCls} min-h-[72px]`}
                          value={bio}
                          onChange={(e) => setBio(e.target.value)}
                          maxLength={512}
                        />
                      </Field>
                      <Field label="Bölgə">
                        <select
                          className={inputCls}
                          value={regionId === "" ? "" : String(regionId)}
                          onChange={(e) => {
                            const v = e.target.value;
                            setRegionId(v ? Number(v) : "");
                            setAreaId("");
                          }}
                        >
                          <option value="">—</option>
                          {(regionsQ.data ?? []).map((r) => (
                            <option key={r.id} value={r.id}>
                              {r.name}
                            </option>
                          ))}
                        </select>
                      </Field>
                      <Field label="Rayon / ərazi">
                        <select
                          className={inputCls}
                          value={areaId === "" ? "" : String(areaId)}
                          disabled={regionId === ""}
                          onChange={(e) => {
                            const v = e.target.value;
                            setAreaId(v ? Number(v) : "");
                          }}
                        >
                          <option value="">—</option>
                          {(areasQ.data ?? []).map((a) => (
                            <option key={a.id} value={a.id}>
                              {a.name}
                            </option>
                          ))}
                        </select>
                      </Field>
                      {isAdmin ? (
                        <Field label="Kurs" className="sm:col-span-2">
                          <select
                            className={inputCls}
                            value={courseIdEdit === "" ? "" : String(courseIdEdit)}
                            onChange={(e) =>
                              setCourseIdEdit(e.target.value ? Number(e.target.value) : "")
                            }
                          >
                            <option value="">Kurs təyin olunmayıb</option>
                            {(coursesQ.data ?? []).map((c) => (
                              <option key={c.id} value={c.id}>
                                {c.name}
                              </option>
                            ))}
                          </select>
                        </Field>
                      ) : null}
                      <Field label="Yeni şifrə (opsional)" className="sm:col-span-2">
                        <input
                          type="password"
                          className={inputCls}
                          value={editPassword}
                          onChange={(e) => setEditPassword(e.target.value)}
                          placeholder="Dəyişmək üçün min 6 simvol"
                          autoComplete="new-password"
                        />
                      </Field>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <Button
                        type="button"
                        disabled={saveMut.isPending || !fullName.trim()}
                        onClick={() => saveMut.mutate()}
                      >
                        {saveMut.isPending ? "Saxlanılır…" : "Dəyişiklikləri saxla"}
                      </Button>
                      {saveMut.isSuccess ? (
                        <span className="text-[13px] text-[#248a3d]">Saxlanıldı.</span>
                      ) : null}
                    </div>
                    {saveMut.isError ? (
                      <p className="text-[13px] text-[#d70015]">{errMsg(saveMut.error)}</p>
                    ) : null}
                  </section>

                  <dl className="grid gap-0 overflow-hidden rounded-[20px] bg-white px-4 py-1 text-[15px] shadow-[0_1px_2px_rgb(0_0_0/0.06)] sm:grid-cols-2">
                    <Meta label="Qeydiyyat" value={formatDt(row.created_at)} />
                    <Meta label="Kabinetdən" value={formatDt(profile.account.member_since)} />
                    <Meta label="User ID" value={profile.account.user_id ?? "—"} />
                    <Meta label="Student ID" value={profile.student.id} />
                    <Meta
                      label="Bölgə / rayon"
                      value={[regionName, areaName].filter(Boolean).join(" · ") || "—"}
                    />
                    {(profile.student.courses?.length ?? 0) > 0 ? (
                      <Meta
                        label="Əlaqəli kurslar"
                        value={profile.student.courses!.join(", ")}
                        className="sm:col-span-2"
                      />
                    ) : null}
                  </dl>

                  {isAdmin && !hasCourse ? (
                    <div className="rounded-[20px] bg-white p-5 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
                      <p className="mb-3 text-[17px] font-semibold text-[#1d1d1f]">Tez kursa yaz</p>
                      <div className="flex flex-wrap gap-2">
                        <select
                          className={`${inputCls} max-w-xs`}
                          value={assignCourseId}
                          onChange={(e) => setAssignCourseId(e.target.value)}
                        >
                          <option value="">Kurs seçin…</option>
                          {(coursesQ.data ?? []).map((c) => (
                            <option key={c.id} value={c.id}>
                              {c.name}
                            </option>
                          ))}
                        </select>
                        <Button
                          size="sm"
                          disabled={assignMut.isPending || !assignCourseId}
                          onClick={() => assignMut.mutate()}
                        >
                          Yaz
                        </Button>
                      </div>
                      {assignMut.isError ? (
                        <p className="mt-2 text-[13px] text-[#d70015]">{errMsg(assignMut.error)}</p>
                      ) : null}
                    </div>
                  ) : null}

                  {!row.has_login && !profile.account.user_id ? (
                    <div className="rounded-[20px] bg-white p-5 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
                      <p className="mb-1 text-[17px] font-semibold text-[#1d1d1f]">Kabinet yarat</p>
                      <p className="mb-3 text-[13px] text-[#6e6e73]">
                        Və ya yuxarıdakı forma ilə e-poçt/FIN + şifrə yazıb «Saxla» — kabinet avtomatik yaranır.
                      </p>
                      <div className="flex flex-wrap gap-2">
                        <input
                          type="email"
                          placeholder="E-poçt"
                          className={`${inputCls} max-w-[200px]`}
                          value={loginEmail}
                          onChange={(e) => setLoginEmail(e.target.value)}
                        />
                        <input
                          type="password"
                          placeholder="Şifrə (min 6)"
                          className={`${inputCls} max-w-[180px]`}
                          value={loginPassword}
                          onChange={(e) => setLoginPassword(e.target.value)}
                        />
                        <Button
                          size="sm"
                          disabled={createLoginMut.isPending}
                          onClick={() => createLoginMut.mutate()}
                        >
                          Yarat
                        </Button>
                      </div>
                      {createLoginMut.isError ? (
                        <p className="mt-2 text-[13px] text-[#d70015]">{errMsg(createLoginMut.error)}</p>
                      ) : null}
                    </div>
                  ) : (
                    <div className="space-y-3 rounded-[20px] bg-white p-5 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
                      <p className="text-[17px] font-semibold text-[#1d1d1f]">Kabinet əməliyyatları</p>
                      <div className="flex flex-wrap gap-2">
                        <input
                          type="password"
                          placeholder="Yeni şifrə"
                          className={`${inputCls} max-w-[180px]`}
                          value={resetPassword}
                          onChange={(e) => setResetPassword(e.target.value)}
                        />
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={resetMut.isPending || resetPassword.length < 6}
                          onClick={() => resetMut.mutate()}
                        >
                          Şifrə reset
                        </Button>
                        {isAdmin ? (
                          <Button
                            size="sm"
                            variant="secondary"
                            disabled={impersonateMut.isPending}
                            onClick={() => {
                              if (window.confirm("Şagird kabinetinə admin baxış rejimində keçilsin?")) {
                                impersonateMut.mutate();
                              }
                            }}
                          >
                            Şagird kimi bax
                          </Button>
                        ) : null}
                        <Button
                          size="sm"
                          variant="ghost"
                          className="text-[#d70015]"
                          disabled={deleteLoginMut.isPending}
                          onClick={() => {
                            if (window.confirm("Kabinet silinsin?")) deleteLoginMut.mutate();
                          }}
                        >
                          Kabineti sil
                        </Button>
                      </div>
                      {resetMut.isError ? (
                        <p className="text-[13px] text-[#d70015]">{errMsg(resetMut.error)}</p>
                      ) : null}
                      {deleteLoginMut.isError ? (
                        <p className="text-[13px] text-[#d70015]">{errMsg(deleteLoginMut.error)}</p>
                      ) : null}
                    </div>
                  )}

                  {hasCourse ? (
                    <Button
                      variant="ghost"
                      className="text-[#d70015]"
                      disabled={deleteMut.isPending || row.has_login}
                      onClick={() => {
                        if (window.confirm("Şagird qeydiyyatı silinsin?")) deleteMut.mutate();
                      }}
                    >
                      Qeydiyyatı sil
                    </Button>
                  ) : null}
                  {deleteMut.isError ? (
                    <p className="text-[13px] text-[#d70015]">{errMsg(deleteMut.error)}</p>
                  ) : null}
                </div>
              )}

              {tab === "results" && <StudentResultsTable results={profile.results} />}
              {tab === "stats" && (
                <div className="grid gap-3 sm:grid-cols-2">
                  <Stat label="İmtahan sayı" value={profile.stats.distinct_exams} />
                  <Stat label="Cəhdlər" value={profile.stats.total_attempts} />
                  <Stat
                    label="Orta faiz"
                    value={
                      profile.stats.average_percent != null ? `${profile.stats.average_percent}%` : "—"
                    }
                  />
                  <Stat
                    label="Ən yaxşı"
                    value={profile.stats.best_percent != null ? `${profile.stats.best_percent}%` : "—"}
                  />
                  <Stat
                    label="Median"
                    value={
                      profile.stats.median_percent != null ? `${profile.stats.median_percent}%` : "—"
                    }
                  />
                  <Stat
                    label="Ən aşağı"
                    value={
                      profile.stats.lowest_percent != null ? `${profile.stats.lowest_percent}%` : "—"
                    }
                  />
                  {profile.exam_summaries.map((ex) => (
                    <div
                      key={ex.exam_id}
                      className="rounded-[20px] bg-white p-4 text-[15px] shadow-[0_1px_2px_rgb(0_0_0/0.06)] sm:col-span-2"
                    >
                      <p className="font-semibold text-[#1d1d1f]">{ex.exam_title}</p>
                      <p className="mt-0.5 text-[13px] text-[#6e6e73]">
                        Cəhd: {ex.attempt_count} · Ən yaxşı: {ex.best_percent ?? "—"}% · Son:{" "}
                        {ex.latest_percent ?? "—"}%
                        {ex.rank != null ? ` · Yer: ${ex.rank}/${ex.total_participants}` : ""}
                      </p>
                    </div>
                  ))}
                </div>
              )}
              {tab === "registrations" && (
                <div className="space-y-2">
                  {profile.registrations.length === 0 ? (
                    <p className="text-[15px] text-[#6e6e73]">Bilet qeydiyyatı yoxdur.</p>
                  ) : (
                    profile.registrations.map((r) => (
                      <div
                        key={r.order_id}
                        className="rounded-[20px] bg-white p-4 text-[15px] shadow-[0_1px_2px_rgb(0_0_0/0.06)]"
                      >
                        <p className="font-medium text-[#1d1d1f]">{r.exam_title ?? r.ticket_title}</p>
                        <p className="mt-0.5 text-[13px] text-[#6e6e73]">
                          {r.course_name} · {r.status} · {formatDt(r.ordered_at)}
                          {r.venue_label ? ` · ${r.venue_label}` : ""}
                          {r.city ? ` · ${r.city}` : ""}
                        </p>
                      </div>
                    ))
                  )}
                </div>
              )}
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function Field({
  label,
  children,
  className = ""
}: {
  label: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={className}>
      <label className="mb-1 block text-[13px] font-medium text-[#6e6e73]">{label}</label>
      {children}
    </div>
  );
}

function Meta({
  label,
  value,
  className = ""
}: {
  label: string;
  value: string | number;
  className?: string;
}) {
  return (
    <div className={`flex justify-between gap-2 border-b border-[#f2f2f7] py-2.5 last:border-0 ${className}`}>
      <dt className="text-[#6e6e73]">{label}</dt>
      <dd className="text-right font-medium text-[#1d1d1f]">{value}</dd>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-[20px] bg-white px-4 py-3 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
      <p className="text-[13px] text-[#6e6e73]">{label}</p>
      <p className="mt-1 text-xl font-semibold tabular-nums tracking-tight text-[#1d1d1f]">{value}</p>
    </div>
  );
}
