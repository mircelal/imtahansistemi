import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { useForm } from "react-hook-form";
import { listOperators } from "../../../api/auth";
import {
  attachCourseOperator,
  detachCourseOperator,
  inviteCourseOperator,
  listCourseStaff,
  resetCourseStaffPassword,
  updateCourseStaff,
  type CourseStaffMember,
} from "../../../api/courses";
import EmptyState from "../../../components/ui/EmptyState";
import { hig } from "../../../design/tokens";
import { useAuthStore } from "../../../store/authStore";
import CourseMenuPermissionsField from "../CourseMenuPermissionsField";

type InviteOperatorForm = {
  email: string;
  full_name: string;
  password: string;
};

type Props = {
  courseId: number;
  canManage: boolean;
  courseMenuPermissions: string[];
};

const fieldClass =
  "min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3.5 text-[15px] text-[#1d1d1f] outline-none placeholder:text-[#8e8e93] focus:bg-white focus:ring-4 focus:ring-[#007aff]/20";

function kindLabel(kind: CourseStaffMember["kind"]) {
  return kind === "manager" ? "Menecer" : "Operator";
}

function errMsg(e: unknown): string {
  if (typeof e === "object" && e && "response" in e) {
    const d = (e as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
    if (typeof d === "string") return d;
  }
  if (e instanceof Error) return e.message;
  return "Əməliyyat alınmadı";
}

function StaffEditSheet({
  courseId,
  member,
  onClose,
}: {
  courseId: number;
  member: CourseStaffMember;
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const [fullName, setFullName] = useState(member.full_name);
  const [email, setEmail] = useState(member.email);
  const [phone, setPhone] = useState(member.phone ?? "");
  const [password, setPassword] = useState("");
  const [password2, setPassword2] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pwOk, setPwOk] = useState(false);

  useEffect(() => {
    setFullName(member.full_name);
    setEmail(member.email);
    setPhone(member.phone ?? "");
    setPassword("");
    setPassword2("");
    setError(null);
    setPwOk(false);
  }, [member]);

  const saveMut = useMutation({
    mutationFn: () =>
      updateCourseStaff(courseId, member.user_id, {
        full_name: fullName.trim(),
        email: email.trim(),
        phone: phone.trim() || null,
      }),
    onSuccess: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["course-staff", courseId] }),
        qc.invalidateQueries({ queryKey: ["course-operators", courseId] }),
        qc.invalidateQueries({ queryKey: ["course-dashboard", courseId] }),
      ]);
      onClose();
    },
    onError: (e) => setError(errMsg(e)),
  });

  const pwMut = useMutation({
    mutationFn: () => resetCourseStaffPassword(courseId, member.user_id, password),
    onSuccess: () => {
      setPassword("");
      setPassword2("");
      setPwOk(true);
      setError(null);
    },
    onError: (e) => {
      setPwOk(false);
      setError(errMsg(e));
    },
  });

  function onSaveProfile(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (!fullName.trim() || !email.trim()) {
      setError("Ad və e-poçt mütləqdir");
      return;
    }
    saveMut.mutate();
  }

  function onResetPw(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setPwOk(false);
    if (password.length < 6) {
      setError("Şifrə ən azı 6 simvol olmalıdır");
      return;
    }
    if (password !== password2) {
      setError("Şifrələr eyni deyil");
      return;
    }
    pwMut.mutate();
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4"
      onClick={onClose}
    >
      <div
        className="max-h-[92vh] w-full overflow-y-auto rounded-t-[20px] bg-white p-5 shadow-xl sm:max-w-xl sm:rounded-[20px] sm:p-6"
        onClick={(ev) => ev.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-labelledby="staff-edit-title"
      >
        <div className="mb-4 flex items-start justify-between gap-3">
          <div>
            <p className={hig.kicker}>{kindLabel(member.kind)}</p>
            <h2 id="staff-edit-title" className="text-[22px] font-semibold text-[#1d1d1f]">
              İstifadəçini redaktə et
            </h2>
          </div>
          <button type="button" className="min-h-11 min-w-11 text-[#6e6e73]" onClick={onClose} aria-label="Bağla">
            ✕
          </button>
        </div>

        <form className="space-y-3" onSubmit={onSaveProfile}>
          <label className="block">
            <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Ad soyad</span>
            <input className={fieldClass} value={fullName} onChange={(e) => setFullName(e.target.value)} required />
          </label>
          <label className="block">
            <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">E-poçt</span>
            <input
              type="email"
              className={fieldClass}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </label>
          <label className="block">
            <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Telefon</span>
            <input className={fieldClass} value={phone} onChange={(e) => setPhone(e.target.value)} />
          </label>
          <button
            type="submit"
            disabled={saveMut.isPending}
            className="inline-flex min-h-11 w-full items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[16px] font-semibold text-white disabled:opacity-50"
          >
            {saveMut.isPending ? "Saxlanır…" : "Profili yadda saxla"}
          </button>
        </form>

        <form className="mt-6 space-y-3 border-t border-[rgb(60_60_67/0.12)] pt-5" onSubmit={onResetPw}>
          <p className="text-[15px] font-semibold text-[#1d1d1f]">Şifrəni sıfırla</p>
          <p className="text-[13px] text-[#6e6e73]">Yeni şifrə daxil edin və istifadəçiyə ötürül.</p>
          <label className="block">
            <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Yeni şifrə</span>
            <input
              type="password"
              autoComplete="new-password"
              className={fieldClass}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              minLength={6}
            />
          </label>
          <label className="block">
            <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Təkrar</span>
            <input
              type="password"
              autoComplete="new-password"
              className={fieldClass}
              value={password2}
              onChange={(e) => setPassword2(e.target.value)}
              minLength={6}
            />
          </label>
          {pwOk ? <p className="text-[14px] text-[#248a3d]">Şifrə yeniləndi.</p> : null}
          <button
            type="submit"
            disabled={pwMut.isPending || password.length < 6}
            className="inline-flex min-h-11 w-full items-center justify-center rounded-[12px] bg-[#1d1d1f] px-4 text-[16px] font-semibold text-white disabled:opacity-50"
          >
            {pwMut.isPending ? "Yenilənir…" : "Şifrəni dəyiş"}
          </button>
        </form>

        {error ? <p className="mt-4 text-[14px] text-[#ff3b30]">{error}</p> : null}
      </div>
    </div>
  );
}

function OperatorMenusSheet({
  courseId,
  member,
  courseMenuPermissions,
  onClose,
}: {
  courseId: number;
  member: CourseStaffMember;
  courseMenuPermissions: string[];
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const [menus, setMenus] = useState<string[]>(member.menu_permissions ?? []);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setMenus(member.menu_permissions ?? []);
    setError(null);
  }, [member]);

  const saveMut = useMutation({
    mutationFn: () =>
      updateCourseStaff(courseId, member.user_id, {
        menu_permissions: menus,
      }),
    onSuccess: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["course-staff", courseId] }),
        qc.invalidateQueries({ queryKey: ["course-operators", courseId] }),
      ]);
      onClose();
    },
    onError: (e) => setError(errMsg(e)),
  });

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4"
      onClick={onClose}
    >
      <div
        className="max-h-[92vh] w-full overflow-y-auto rounded-t-[20px] bg-white p-5 shadow-xl sm:max-w-xl sm:rounded-[20px] sm:p-6"
        onClick={(ev) => ev.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-labelledby="operator-menus-title"
      >
        <div className="mb-4 flex items-start justify-between gap-3">
          <div>
            <p className={hig.kicker}>Operator menyuları</p>
            <h2 id="operator-menus-title" className="text-[22px] font-semibold text-[#1d1d1f]">
              {member.full_name}
            </h2>
          </div>
          <button type="button" className="min-h-11 min-w-11 text-[#6e6e73]" onClick={onClose} aria-label="Bağla">
            ✕
          </button>
        </div>

        <CourseMenuPermissionsField
          value={menus}
          onChange={setMenus}
          allowedKeys={courseMenuPermissions}
          disabled={saveMut.isPending}
          description="Operator yalnız sizin ona açdığınız menyuları görür. İdarə paneli həmişə açıqdır."
        />

        {error ? <p className="mt-4 text-[14px] text-[#ff3b30]">{error}</p> : null}

        <div className="mt-5 flex gap-2">
          <button
            type="button"
            className="inline-flex min-h-11 flex-1 items-center justify-center rounded-[12px] bg-[#f2f2f7] px-4 text-[15px] font-semibold text-[#1d1d1f]"
            onClick={onClose}
          >
            Ləğv et
          </button>
          <button
            type="button"
            disabled={saveMut.isPending}
            className="inline-flex min-h-11 flex-1 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white disabled:opacity-50"
            onClick={() => saveMut.mutate()}
          >
            {saveMut.isPending ? "Saxlanır…" : "Yadda saxla"}
          </button>
        </div>
      </div>
    </div>
  );
}

export default function OperatorsTab({ courseId, canManage, courseMenuPermissions }: Props) {
  const qc = useQueryClient();
  const isAdmin = useAuthStore((s) => s.user?.role === "admin");
  const [attachUserId, setAttachUserId] = useState("");
  const [editing, setEditing] = useState<CourseStaffMember | null>(null);
  const [editingMenus, setEditingMenus] = useState<CourseStaffMember | null>(null);
  const [inviteMenus, setInviteMenus] = useState<string[]>(courseMenuPermissions);
  const [inviteMenusTouched, setInviteMenusTouched] = useState(false);

  const courseMenusKey = courseMenuPermissions.join(",");
  useEffect(() => {
    if (!inviteMenusTouched) {
      setInviteMenus(courseMenuPermissions);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [courseMenusKey, inviteMenusTouched]);

  const inviteForm = useForm<InviteOperatorForm>({
    defaultValues: { email: "", full_name: "", password: "" },
  });

  const staffQ = useQuery({
    queryKey: ["course-staff", courseId],
    queryFn: () => listCourseStaff(courseId),
    enabled: canManage,
  });

  const poolQ = useQuery({
    queryKey: ["auth-operators-pool"],
    queryFn: listOperators,
    enabled: canManage,
  });

  const staff = staffQ.data ?? [];
  const managers = staff.filter((s) => s.kind === "manager");
  const operators = staff.filter((s) => s.kind === "operator");
  const assignedIds = new Set(operators.map((o) => o.user_id));
  const attachCandidates = (poolQ.data ?? []).filter((u) => u.role === "operator" && !assignedIds.has(u.id));

  const attachMut = useMutation({
    mutationFn: () => attachCourseOperator(courseId, Number(attachUserId)),
    onSuccess: async () => {
      setAttachUserId("");
      await qc.invalidateQueries({ queryKey: ["course-staff", courseId] });
      await qc.invalidateQueries({ queryKey: ["course-operators", courseId] });
      await qc.invalidateQueries({ queryKey: ["course-dashboard", courseId] });
    },
  });

  const inviteMut = useMutation({
    mutationFn: (payload: InviteOperatorForm) =>
      inviteCourseOperator(courseId, { ...payload, menu_permissions: inviteMenus }),
    onSuccess: async () => {
      inviteForm.reset();
      setInviteMenus(courseMenuPermissions);
      setInviteMenusTouched(false);
      await qc.invalidateQueries({ queryKey: ["course-staff", courseId] });
      await qc.invalidateQueries({ queryKey: ["course-operators", courseId] });
      await qc.invalidateQueries({ queryKey: ["auth-operators-pool"] });
      await qc.invalidateQueries({ queryKey: ["course-dashboard", courseId] });
    },
  });

  const detachMut = useMutation({
    mutationFn: (operatorUserId: number) => detachCourseOperator(courseId, operatorUserId),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["course-staff", courseId] });
      await qc.invalidateQueries({ queryKey: ["course-operators", courseId] });
      await qc.invalidateQueries({ queryKey: ["course-dashboard", courseId] });
    },
  });

  if (!canManage) {
    return (
      <EmptyState
        title="Giriş məhdudiyyəti"
        description="İstifadəçi idarəetməsi yalnız menecer və administrator üçündür."
      />
    );
  }

  return (
    <div className="space-y-6">
      {editing ? (
        <StaffEditSheet courseId={courseId} member={editing} onClose={() => setEditing(null)} />
      ) : null}
      {editingMenus ? (
        <OperatorMenusSheet
          courseId={courseId}
          member={editingMenus}
          courseMenuPermissions={courseMenuPermissions}
          onClose={() => setEditingMenus(null)}
        />
      ) : null}

      <section className={`${hig.card} p-5`}>
        <h2 className="text-[20px] font-semibold text-[#1d1d1f]">Kurs istifadəçiləri</h2>
        <p className="mt-1 text-[15px] text-[#6e6e73]">
          Menecer və operatorlar. {isAdmin ? "Admin profil və şifrəni dəyişə bilər." : "Profil və şifrəni dəyişə bilərsiniz."}
        </p>

        <div className="mt-5 space-y-3">
          <p className="text-[12px] font-semibold uppercase tracking-[0.06em] text-[#6e6e73]">Menecer</p>
          {staffQ.isLoading ? (
            <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
          ) : managers.length === 0 ? (
            <p className="text-[15px] text-[#6e6e73]">Menecer tapılmadı.</p>
          ) : (
            managers.map((m) => (
              <div
                key={m.user_id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-[14px] bg-[#f2f2f7] px-4 py-3"
              >
                <div className="min-w-0">
                  <p className="text-[17px] font-semibold text-[#1d1d1f]">{m.full_name}</p>
                  <p className="text-[13px] text-[#6e6e73]">
                    {m.email}
                    {m.phone ? ` · ${m.phone}` : ""}
                  </p>
                </div>
                <button
                  type="button"
                  className="inline-flex min-h-11 items-center rounded-[12px] bg-white px-4 text-[15px] font-semibold text-[#007aff]"
                  onClick={() => setEditing(m)}
                >
                  Redaktə
                </button>
              </div>
            ))
          )}
        </div>

        <div className="mt-6 space-y-3">
          <p className="text-[12px] font-semibold uppercase tracking-[0.06em] text-[#6e6e73]">Operatorlar</p>
          {operators.length === 0 ? (
            <p className="text-[15px] text-[#6e6e73]">Hələ operator yoxdur.</p>
          ) : (
            operators.map((op) => (
              <div
                key={op.user_id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-[14px] bg-[#f2f2f7] px-4 py-3"
              >
                <div className="min-w-0">
                  <p className="text-[17px] font-semibold text-[#1d1d1f]">{op.full_name}</p>
                  <p className="text-[13px] text-[#6e6e73]">
                    {op.email}
                    {op.phone ? ` · ${op.phone}` : ""}
                  </p>
                  <p className="mt-0.5 text-[12px] text-[#6e6e73]">
                    Menyular: {(op.menu_permissions ?? []).length} / {courseMenuPermissions.length}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    className="inline-flex min-h-11 items-center rounded-[12px] bg-[#007aff]/10 px-4 text-[15px] font-semibold text-[#007aff]"
                    onClick={() => setEditingMenus(op)}
                  >
                    Menyular
                  </button>
                  <button
                    type="button"
                    className="inline-flex min-h-11 items-center rounded-[12px] bg-white px-4 text-[15px] font-semibold text-[#007aff]"
                    onClick={() => setEditing(op)}
                  >
                    Redaktə
                  </button>
                  <button
                    type="button"
                    className="inline-flex min-h-11 items-center rounded-[12px] px-3 text-[15px] font-medium text-[#ff3b30]"
                    disabled={detachMut.isPending}
                    onClick={() => {
                      if (window.confirm(`${op.full_name} bu kursdan çıxarılsın?`)) {
                        detachMut.mutate(op.user_id);
                      }
                    }}
                  >
                    Çıxar
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      </section>

      <section className={`${hig.card} p-5`}>
        <h3 className="text-[17px] font-semibold text-[#1d1d1f]">Operator əlavə et</h3>
        <div className="mt-4 flex flex-wrap gap-3">
          <div className="min-w-[220px] flex-1">
            <label className="block text-[13px] font-medium text-[#6e6e73]">Mövcud operator</label>
            <div className="mt-1 flex gap-2">
              <select
                className={fieldClass}
                value={attachUserId}
                onChange={(e) => setAttachUserId(e.target.value)}
              >
                <option value="">— seçin —</option>
                {attachCandidates.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.full_name} ({u.email})
                  </option>
                ))}
              </select>
              <button
                type="button"
                disabled={attachUserId === "" || attachMut.isPending}
                className="inline-flex min-h-11 shrink-0 items-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white disabled:opacity-50"
                onClick={() => attachMut.mutate()}
              >
                Əlavə et
              </button>
            </div>
          </div>
        </div>

        <form
          className="mt-5 grid gap-3 border-t border-[rgb(60_60_67/0.12)] pt-5 sm:grid-cols-3"
          onSubmit={inviteForm.handleSubmit((v) => inviteMut.mutate(v))}
        >
          <p className="text-[15px] font-semibold text-[#1d1d1f] sm:col-span-3">Yeni operator hesabı</p>
          <input
            className={fieldClass}
            placeholder="Tam ad"
            {...inviteForm.register("full_name", { required: true })}
          />
          <input
            type="email"
            className={fieldClass}
            placeholder="E-poçt"
            {...inviteForm.register("email", { required: true })}
          />
          <input
            type="password"
            className={fieldClass}
            placeholder="Şifrə (min. 6)"
            autoComplete="new-password"
            {...inviteForm.register("password", { required: true, minLength: 6 })}
          />
          <div className="sm:col-span-3">
            <p className="mb-2 text-[13px] font-semibold text-[#1d1d1f]">Operator üçün açıq menyular</p>
            <CourseMenuPermissionsField
              value={inviteMenus}
              onChange={(next) => {
                setInviteMenusTouched(true);
                setInviteMenus(next);
              }}
              allowedKeys={courseMenuPermissions}
              disabled={inviteMut.isPending}
              description="Yalnız kursunuzda açıq olan menyulardan seçim edə bilərsiniz."
            />
          </div>
          {inviteMut.isError ? (
            <p className="text-[14px] text-[#ff3b30] sm:col-span-3">{errMsg(inviteMut.error)}</p>
          ) : null}
          <button
            type="submit"
            disabled={inviteMut.isPending}
            className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#1d1d1f] px-4 text-[15px] font-semibold text-white disabled:opacity-50 sm:col-span-3"
          >
            Operator yarat və kursa bağla
          </button>
        </form>
      </section>
    </div>
  );
}
