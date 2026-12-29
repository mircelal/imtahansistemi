import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { listOperators, me, updateMe } from "../../api/auth";
import { useAuthStore } from "../../store/authStore";
import {
  deleteCourseLogo,
  updateCourse,
  updateCourseStaff,
  uploadCourseLogo,
  type CourseDashboard,
} from "../../api/courses";
import { hig } from "../../design/tokens";
import CourseLocationFields from "./CourseLocationFields";
import CourseMapPicker, { getCourseCoords, saveCourseCoords, type CourseCoords } from "./CourseMapPicker";
import CourseMenuPermissionsField from "./CourseMenuPermissionsField";

const fieldClass =
  "min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3.5 text-[15px] text-[#1d1d1f] outline-none placeholder:text-[#8e8e93] focus:bg-white focus:ring-4 focus:ring-[#007aff]/20";

type Props = {
  courseId: number;
  dashboard: CourseDashboard;
  adminTools?: boolean;
  onClose: () => void;
};

type FormState = {
  name: string;
  description: string;
  is_active: boolean;
  manager_id: number;
  can_create_own_exams: boolean;
  can_check_answers: boolean;
  can_design_sheets: boolean;
  address: string;
  phone: string;
  email: string;
  map_url: string;
  region_id: number | "";
  area_id: number | "";
  manager_name: string;
};

function fromDashboard(d: CourseDashboard): FormState {
  return {
    name: d.course_name ?? "",
    description: d.course_description ?? "",
    is_active: d.is_active !== false,
    manager_id: d.manager_id,
    can_create_own_exams: d.can_create_own_exams !== false,
    can_check_answers: d.can_check_answers !== false,
    can_design_sheets: d.can_design_sheets !== false,
    address: d.address ?? "",
    phone: d.phone ?? "",
    email: d.email ?? "",
    map_url: d.map_url ?? "",
    region_id: d.region_id ?? "",
    area_id: d.area_id ?? "",
    manager_name: d.manager_name ?? "",
  };
}

function errMsg(e: unknown): string {
  if (typeof e === "object" && e && "response" in e) {
    const d = (e as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d) && d[0] && typeof (d[0] as { msg?: string }).msg === "string") {
      return (d[0] as { msg: string }).msg;
    }
  }
  if (e instanceof Error) return e.message;
  return "Saxlanılmadı";
}

export default function CourseAdminEditSheet({ courseId, dashboard, adminTools = true, onClose }: Props) {
  const qc = useQueryClient();
  const user = useAuthStore((s) => s.user);
  const setUser = useAuthStore((s) => s.setUser);
  const [form, setForm] = useState<FormState>(() => fromDashboard(dashboard));
  const [accountName, setAccountName] = useState(user?.full_name ?? "");
  const [accountEmail, setAccountEmail] = useState(user?.email ?? "");
  const [accountPhone, setAccountPhone] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [logoBusy, setLogoBusy] = useState(false);
  const [capBusy, setCapBusy] = useState(false);
  const [menuPerms, setMenuPerms] = useState<string[]>(() => dashboard.menu_permissions ?? []);
  const holdFormUntil = useRef(0);

  useEffect(() => {
    if (Date.now() < holdFormUntil.current) return;
    setForm(fromDashboard(dashboard));
    setMenuPerms(dashboard.menu_permissions ?? []);
  }, [dashboard]);

  useEffect(() => {
    let alive = true;
    void me()
      .then((u) => {
        if (!alive) return;
        setAccountName(u.full_name);
        setAccountEmail(u.email);
        setAccountPhone(u.phone || "");
      })
      .catch(() => {
        if (alive) setError("Şəxsi məlumat yüklənmədi.");
      });
    return () => {
      alive = false;
    };
  }, []);

  const staffQ = useQuery({
    queryKey: ["auth-operators"],
    queryFn: listOperators,
    enabled: adminTools,
  });

  const coordsQ = useQuery({
    queryKey: ["course-coords", courseId],
    queryFn: () => getCourseCoords(courseId),
  });
  const [coords, setCoords] = useState<CourseCoords | null>(null);

  const saveMut = useMutation({
    mutationFn: async () => {
      const name = form.name.trim();
      if (!name) throw new Error("Kurs adı boş ola bilməz");
      const personalName = accountName.trim();
      const personalEmail = accountEmail.trim();
      if (personalName.length < 2) throw new Error("Ad ən azı 2 simvol olmalıdır");
      if (!personalEmail) throw new Error("E-poçt lazımdır");
      const selfIsManager = user?.id === form.manager_id;
      const managerName = selfIsManager ? personalName : form.manager_name.trim();
      if (managerName.length < 2) throw new Error("Menecer adı ən azı 2 simvol olmalıdır");
      await updateCourse(courseId, {
        name,
        description: form.description.trim() || null,
        ...(adminTools ? { is_active: form.is_active, manager_id: form.manager_id } : {}),
        address: form.address.trim() || null,
        phone: form.phone.trim() || null,
        email: form.email.trim() || null,
        map_url: form.map_url.trim() || null,
        region_id: form.region_id === "" ? null : Number(form.region_id),
        area_id: form.area_id === "" ? null : Number(form.area_id),
      });
      if (coords) {
        await saveCourseCoords(courseId, coords);
        qc.setQueryData(["course-coords", courseId], coords);
      }
      const updated = await updateMe({
        full_name: personalName,
        email: personalEmail,
        phone: accountPhone.trim() || null,
      });
      setUser({
        id: updated.id,
        email: updated.email,
        full_name: updated.full_name,
        role: updated.role,
        linked_student_id: updated.linked_student_id,
      });
      if (!selfIsManager && managerName !== (dashboard.manager_name ?? "").trim()) {
        await updateCourseStaff(courseId, form.manager_id, { full_name: managerName });
      }
    },
    onSuccess: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["course-dashboard", courseId] }),
        qc.invalidateQueries({ queryKey: ["courses"] }),
        qc.invalidateQueries({ queryKey: ["course", courseId] }),
      ]);
      onClose();
    },
    onError: (e) => setError(errMsg(e)),
  });

  function patch<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  async function saveFlag(
    key: "is_active" | "can_create_own_exams" | "can_check_answers" | "can_design_sheets",
    next: boolean,
  ) {
    const prev = form[key];
    patch(key, next);
    setError(null);
    setCapBusy(true);
    holdFormUntil.current = Date.now() + 2000;
    try {
      await updateCourse(courseId, { [key]: next });
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["course-dashboard", courseId] }),
        qc.invalidateQueries({ queryKey: ["courses"] }),
        qc.invalidateQueries({ queryKey: ["course", courseId] }),
      ]);
    } catch (e) {
      patch(key, prev);
      setError(errMsg(e));
    } finally {
      setCapBusy(false);
    }
  }

  async function saveMenuPermissions(next: string[]) {
    const prev = menuPerms;
    setMenuPerms(next);
    setError(null);
    setCapBusy(true);
    holdFormUntil.current = Date.now() + 2000;
    try {
      await updateCourse(courseId, { menu_permissions: next });
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["course-dashboard", courseId] }),
        qc.invalidateQueries({ queryKey: ["courses"] }),
      ]);
    } catch (e) {
      setMenuPerms(prev);
      setError(errMsg(e));
    } finally {
      setCapBusy(false);
    }
  }

  async function onLogoPick(file: File | null) {
    if (!file) return;
    setLogoBusy(true);
    setError(null);
    try {
      await uploadCourseLogo(courseId, file);
      await qc.invalidateQueries({ queryKey: ["course-dashboard", courseId] });
      await qc.invalidateQueries({ queryKey: ["courses"] });
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setLogoBusy(false);
    }
  }

  async function onLogoDelete() {
    setLogoBusy(true);
    setError(null);
    try {
      await deleteCourseLogo(courseId);
      await qc.invalidateQueries({ queryKey: ["course-dashboard", courseId] });
      await qc.invalidateQueries({ queryKey: ["courses"] });
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setLogoBusy(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    saveMut.mutate();
  }

  const managers = (staffQ.data ?? []).filter(
    (u) => u.role === "manager" || u.role === "admin" || u.id === form.manager_id
  );

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4"
      onClick={onClose}
    >
      <div
        className="max-h-[92vh] w-full overflow-y-auto rounded-t-[20px] bg-white p-5 shadow-xl sm:max-w-3xl sm:rounded-[20px] sm:p-6 md:p-7"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-labelledby="course-edit-title"
      >
        <div className="mb-4 flex items-start justify-between gap-3">
          <div>
            <p className={hig.kicker}>{adminTools ? "Admin" : "Kurs"}</p>
            <h2 id="course-edit-title" className="text-[22px] font-semibold text-[#1d1d1f]">
              Kursu redaktə et
            </h2>
          </div>
          <button type="button" className="min-h-11 min-w-11 text-[#6e6e73]" onClick={onClose} aria-label="Bağla">
            ✕
          </button>
        </div>

        <form className="space-y-5" onSubmit={onSubmit}>
          <div className="flex items-center gap-4">
            {dashboard.has_logo ? (
              <img
                src={`/api/courses/${courseId}/logo?t=${Date.now()}`}
                alt=""
                className="h-16 w-16 rounded-[16px] object-cover"
              />
            ) : (
              <div className="flex h-16 w-16 items-center justify-center rounded-[16px] bg-[#e8e8ed] text-[20px] font-semibold">
                {(form.name || "K").charAt(0).toUpperCase()}
              </div>
            )}
            <div className="flex flex-wrap gap-3 text-[14px]">
              <label className="cursor-pointer font-semibold text-[#007aff]">
                Logo yüklə
                <input
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  className="hidden"
                  disabled={logoBusy || saveMut.isPending}
                  onChange={(e) => {
                    void onLogoPick(e.target.files?.[0] ?? null);
                    e.target.value = "";
                  }}
                />
              </label>
              {dashboard.has_logo ? (
                <button
                  type="button"
                  className="font-medium text-[#6e6e73]"
                  disabled={logoBusy || saveMut.isPending}
                  onClick={() => void onLogoDelete()}
                >
                  Logonu sil
                </button>
              ) : null}
            </div>
          </div>

          <fieldset className="space-y-3">
            <legend className="text-[13px] font-semibold uppercase tracking-[0.06em] text-[#6e6e73]">
              Şəxsi məlumat
            </legend>
            <label className="block">
              <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Ad</span>
              <input
                className={fieldClass}
                value={accountName}
                onChange={(e) => setAccountName(e.target.value)}
                required
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">E-poçt</span>
              <input
                className={fieldClass}
                type="email"
                value={accountEmail}
                onChange={(e) => setAccountEmail(e.target.value)}
                required
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Telefon</span>
              <input
                className={fieldClass}
                value={accountPhone}
                onChange={(e) => setAccountPhone(e.target.value)}
              />
            </label>
          </fieldset>

          <label className="block">
            <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Kurs adı</span>
            <input
              className={fieldClass}
              value={form.name}
              onChange={(e) => patch("name", e.target.value)}
              required
            />
          </label>

          <label className="block">
            <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Təsvir</span>
            <textarea
              rows={3}
              className={`${fieldClass} min-h-[88px] resize-none py-2.5`}
              value={form.description}
              onChange={(e) => patch("description", e.target.value)}
            />
          </label>

          {adminTools ? (
            <label className="flex min-h-11 items-center justify-between gap-3 rounded-[12px] bg-[#f2f2f7] px-3.5">
              <span className="text-[15px] font-medium text-[#1d1d1f]">Aktiv kurs</span>
              <input
                type="checkbox"
                className="h-5 w-5 accent-[#007aff]"
                checked={form.is_active}
                disabled={capBusy}
                onChange={(e) => void saveFlag("is_active", e.target.checked)}
              />
            </label>
          ) : null}

          {adminTools ? (
            <label className="block">
              <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Menecer</span>
              <select
                className={fieldClass}
                value={form.manager_id}
                onChange={(e) => {
                  const id = Number(e.target.value);
                  patch("manager_id", id);
                  const picked = managers.find((u) => u.id === id);
                  if (picked) patch("manager_name", picked.full_name);
                }}
              >
                {managers.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.full_name} ({u.role}) — {u.email}
                  </option>
                ))}
              </select>
            </label>
          ) : null}

          {user?.id === form.manager_id ? null : (
            <label className="block">
              <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Menecer adı</span>
              <input
                className={fieldClass}
                value={form.manager_name}
                onChange={(e) => patch("manager_name", e.target.value)}
              />
            </label>
          )}

          {adminTools ? (
            <fieldset className="space-y-2">
              <legend className="text-[13px] font-semibold uppercase tracking-[0.06em] text-[#6e6e73]">
                Menyu icazələri
              </legend>
              <CourseMenuPermissionsField
                value={menuPerms}
                disabled={capBusy}
                onChange={(next) => void saveMenuPermissions(next)}
              />
            </fieldset>
          ) : null}

          <fieldset className="space-y-3">
            <legend className="text-[13px] font-semibold uppercase tracking-[0.06em] text-[#6e6e73]">
              Əlaqə
            </legend>
            <label className="block">
              <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Ünvan</span>
              <input
                className={fieldClass}
                value={form.address}
                onChange={(e) => patch("address", e.target.value)}
              />
            </label>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block">
                <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Telefon</span>
                <input
                  className={fieldClass}
                  value={form.phone}
                  onChange={(e) => patch("phone", e.target.value)}
                />
              </label>
              <label className="block">
                <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">E-poçt</span>
                <input
                  type="email"
                  className={fieldClass}
                  value={form.email}
                  onChange={(e) => patch("email", e.target.value)}
                />
              </label>
            </div>
            <label className="block">
              <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Xəritə linki</span>
              <input
                className={fieldClass}
                value={form.map_url}
                onChange={(e) => patch("map_url", e.target.value)}
              />
            </label>
            <CourseLocationFields
              regionId={form.region_id}
              areaId={form.area_id}
              disabled={saveMut.isPending}
              onRegionChange={(id) => {
                patch("region_id", id);
                patch("area_id", "");
              }}
              onAreaChange={(id) => patch("area_id", id)}
            />
            {coordsQ.data ? (
              <CourseMapPicker value={coords ?? coordsQ.data} disabled={saveMut.isPending} onChange={setCoords} />
            ) : coordsQ.isError ? (
              <p className="text-[13px] text-[#ff3b30]">Xəritə yüklənmədi.</p>
            ) : null}
          </fieldset>

          {error ? <p className="text-[14px] text-[#ff3b30]">{error}</p> : null}

          <div className="flex flex-wrap gap-2 pt-1">
            <button
              type="submit"
              disabled={saveMut.isPending || logoBusy}
              className="inline-flex min-h-11 flex-1 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[17px] font-semibold text-white disabled:opacity-50"
            >
              {saveMut.isPending ? "Saxlanır…" : "Yadda saxla"}
            </button>
            <button
              type="button"
              className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-semibold text-[#007aff]"
              onClick={onClose}
              disabled={saveMut.isPending}
            >
              Ləğv et
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
