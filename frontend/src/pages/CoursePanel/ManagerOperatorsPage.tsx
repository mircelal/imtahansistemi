import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, Navigate, useSearchParams } from "react-router-dom";
import { listOperators } from "../../api/auth";
import {
  attachCourseOperator,
  detachCourseOperator,
  inviteCourseOperator,
  listCourseOperatorSales,
  listCourseOperatorsSalesOverview,
  listCourses,
  resetCourseStaffPassword,
  updateCourseStaff,
  type CourseOperatorSalesOverviewItem,
} from "../../api/courses";
import SalesPeriodPicker from "../../components/sales/SalesPeriodPicker";
import {
  applyPeriodToSearchParams,
  periodFromSearchParams,
  periodToApiParams,
  type SalesPeriodRange,
} from "../../components/sales/salesPeriod";
import EmptyState from "../../components/ui/EmptyState";
import PageHeader from "../../components/ui/PageHeader";
import { hig } from "../../design/tokens";
import { useAuthStore } from "../../store/authStore";
import { formatDateTime } from "../../utils/dateFormat";
import CourseMenuPermissionsField from "./CourseMenuPermissionsField";

const VIEW_KEY = "operators_view_mode";
type ViewMode = "cards" | "table";
type DetailTab = "sales" | "menus" | "profile";

const fieldClass =
  "min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3.5 text-[15px] text-[#1d1d1f] outline-none transition placeholder:text-[#8e8e93] focus:bg-white focus:ring-4 focus:ring-[#007aff]/20";

function readViewMode(): ViewMode {
  try {
    const v = localStorage.getItem(VIEW_KEY);
    if (v === "table" || v === "cards") return v;
  } catch {
    /* ignore */
  }
  return "cards";
}

function money(n: number) {
  return `${n.toFixed(2)} AZN`;
}

function errMsg(e: unknown): string {
  if (typeof e === "object" && e && "response" in e) {
    const d = (e as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
    if (typeof d === "string") return d;
  }
  if (e instanceof Error) return e.message;
  return "Əməliyyat alınmadı";
}

function QuietStat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="px-5 py-4">
      <p className="text-[12px] font-medium text-[#6e6e73]">{label}</p>
      <p className="mt-1 text-[22px] font-semibold tabular-nums tracking-tight text-[#1d1d1f]">{value}</p>
    </div>
  );
}

function ViewToggle({ value, onChange }: { value: ViewMode; onChange: (v: ViewMode) => void }) {
  return (
    <div className="inline-flex rounded-[10px] bg-[#e8e8ed] p-0.5 text-[13px] font-medium">
      <button
        type="button"
        onClick={() => onChange("cards")}
        className={`min-h-9 rounded-[8px] px-3 transition ${
          value === "cards" ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
        }`}
      >
        Kartlar
      </button>
      <button
        type="button"
        onClick={() => onChange("table")}
        className={`min-h-9 rounded-[8px] px-3 transition ${
          value === "table" ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
        }`}
      >
        Cədvəl
      </button>
    </div>
  );
}

function OperatorCard({
  op,
  courseMenuCount,
  selected,
  onToggle,
  onOpen,
}: {
  op: CourseOperatorSalesOverviewItem;
  courseMenuCount: number;
  selected: boolean;
  onToggle: () => void;
  onOpen: () => void;
}) {
  return (
    <article
      className={`${hig.card} group overflow-hidden transition hover:shadow-[0_4px_20px_rgb(0_0_0/0.06)] ${
        selected ? "ring-2 ring-[#007aff]/40" : ""
      }`}
    >
      <div className="flex items-start gap-2 p-5 pb-0">
        <input
          type="checkbox"
          className="mt-1 h-5 w-5 shrink-0 accent-[#007aff]"
          checked={selected}
          onChange={onToggle}
          aria-label={`${op.full_name} seç`}
        />
        <button type="button" onClick={onOpen} className="min-w-0 flex-1 pb-5 text-left">
          <div className="flex items-start gap-3.5">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-[14px] bg-[#e8e8ed] text-[17px] font-semibold text-[#1d1d1f]">
              {op.full_name.charAt(0).toUpperCase()}
            </div>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="truncate text-[17px] font-semibold tracking-tight text-[#1d1d1f] group-hover:text-[#007aff]">
                  {op.full_name}
                </h3>
                <span className="inline-flex items-center rounded-full bg-[#e8f8ee] px-2 py-0.5 text-[11px] font-medium text-[#248a3d]">
                  Aktiv
                </span>
                <span className="inline-flex items-center rounded-full bg-[#f2f2f7] px-2 py-0.5 text-[11px] font-medium text-[#6e6e73]">
                  Menyular: {op.menu_permissions.length}/{courseMenuCount}
                </span>
              </div>
              {op.last_sale_at ? (
                <p className="mt-1 text-[13px] text-[#6e6e73]">Son satış {formatDateTime(op.last_sale_at)}</p>
              ) : (
                <p className="mt-1 text-[13px] text-[#aeaeb2]">Bu dövrdə satış yoxdur</p>
              )}
            </div>
          </div>
          <div className="mt-5 grid grid-cols-3 gap-2 rounded-[12px] bg-[#f2f2f7]/80 px-3 py-3">
            <div>
              <p className="text-[11px] font-medium uppercase tracking-[0.04em] text-[#86868b]">Şagird</p>
              <p className="mt-0.5 text-[18px] font-semibold tabular-nums text-[#1d1d1f]">{op.students_count}</p>
            </div>
            <div>
              <p className="text-[11px] font-medium uppercase tracking-[0.04em] text-[#86868b]">Bilet</p>
              <p className="mt-0.5 text-[18px] font-semibold tabular-nums text-[#1d1d1f]">{op.tickets}</p>
            </div>
            <div>
              <p className="text-[11px] font-medium uppercase tracking-[0.04em] text-[#86868b]">Gəlir</p>
              <p className="mt-0.5 text-[15px] font-semibold tabular-nums text-[#1d1d1f]">{money(op.revenue)}</p>
            </div>
          </div>
        </button>
      </div>
    </article>
  );
}

function CreateOperatorModal({
  courseId,
  courseMenuPermissions,
  existingOperatorIds,
  onClose,
}: {
  courseId: number;
  courseMenuPermissions: string[];
  existingOperatorIds: Set<number>;
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const [mode, setMode] = useState<"new" | "existing">("new");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [attachUserId, setAttachUserId] = useState("");
  const [menus, setMenus] = useState<string[]>(courseMenuPermissions);
  const [error, setError] = useState<string | null>(null);

  const poolQ = useQuery({
    queryKey: ["auth-operators-pool"],
    queryFn: listOperators,
  });
  const candidates = (poolQ.data ?? []).filter((u) => u.role === "operator" && !existingOperatorIds.has(u.id));

  const invalidate = async () => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["course-operators-sales-overview", courseId] }),
      qc.invalidateQueries({ queryKey: ["course-staff", courseId] }),
      qc.invalidateQueries({ queryKey: ["course-operators", courseId] }),
      qc.invalidateQueries({ queryKey: ["auth-operators-pool"] }),
      qc.invalidateQueries({ queryKey: ["course-dashboard", courseId] }),
    ]);
  };

  const inviteMut = useMutation({
    mutationFn: () =>
      inviteCourseOperator(courseId, {
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        menu_permissions: menus,
      }),
    onSuccess: async () => {
      await invalidate();
      onClose();
    },
    onError: (e) => setError(errMsg(e)),
  });

  const attachMut = useMutation({
    mutationFn: () => attachCourseOperator(courseId, Number(attachUserId), menus),
    onSuccess: async () => {
      await invalidate();
      onClose();
    },
    onError: (e) => setError(errMsg(e)),
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (mode === "new") {
      if (!fullName.trim() || !email.trim() || password.length < 6) {
        setError("Ad, e-poçt və ən azı 6 simvolluq şifrə daxil edin");
        return;
      }
      inviteMut.mutate();
    } else {
      if (!attachUserId) {
        setError("Operator seçin");
        return;
      }
      attachMut.mutate();
    }
  }

  const busy = inviteMut.isPending || attachMut.isPending;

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
        aria-labelledby="create-op-title"
      >
        <div className="mb-4 flex items-start justify-between gap-3">
          <div>
            <p className={hig.kicker}>Yeni operator</p>
            <h2 id="create-op-title" className="text-[22px] font-semibold text-[#1d1d1f]">
              Operator əlavə et
            </h2>
          </div>
          <button type="button" className="min-h-11 min-w-11 text-[#6e6e73]" onClick={onClose} aria-label="Bağla">
            ✕
          </button>
        </div>

        <div className="mb-4 inline-flex w-full rounded-[12px] bg-[#e8e8ed] p-1 text-[14px] font-semibold">
          <button
            type="button"
            onClick={() => {
              setMode("new");
              setError(null);
            }}
            className={`min-h-9 flex-1 rounded-[9px] transition ${
              mode === "new" ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
            }`}
          >
            Yeni hesab yarat
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("existing");
              setError(null);
            }}
            className={`min-h-9 flex-1 rounded-[9px] transition ${
              mode === "existing" ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
            }`}
          >
            Mövcud operatoru bağla
          </button>
        </div>

        <form className="space-y-4" onSubmit={onSubmit}>
          {mode === "new" ? (
            <div className="space-y-3">
              <label className="block">
                <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Ad soyad</span>
                <input
                  className={fieldClass}
                  placeholder="Məs. Aysel Əliyeva"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                />
              </label>
              <label className="block">
                <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">E-poçt</span>
                <input
                  type="email"
                  className={fieldClass}
                  placeholder="operator@kurs.az"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </label>
              <label className="block">
                <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Şifrə (min. 6 simvol)</span>
                <input
                  type="password"
                  autoComplete="new-password"
                  className={fieldClass}
                  placeholder="••••••"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  minLength={6}
                  required
                />
              </label>
            </div>
          ) : (
            <label className="block">
              <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Mövcud operator</span>
              <select
                className={fieldClass}
                value={attachUserId}
                onChange={(e) => setAttachUserId(e.target.value)}
                required
              >
                <option value="">— seçin —</option>
                {candidates.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.full_name} ({u.email})
                  </option>
                ))}
              </select>
            </label>
          )}

          <div className="border-t border-[rgb(60_60_67/0.12)] pt-4">
            <p className="mb-2 text-[14px] font-semibold text-[#1d1d1f]">Açıq menyular</p>
            <CourseMenuPermissionsField
              value={menus}
              onChange={setMenus}
              allowedKeys={courseMenuPermissions}
              disabled={busy}
              description="Operator yalnız sizin ona açdığınız menyuları görür. İdarə paneli həmişə açıqdır."
            />
          </div>

          {error ? <p className="text-[14px] text-[#ff3b30]">{error}</p> : null}

          <div className="flex gap-2 pt-1">
            <button
              type="button"
              className="inline-flex min-h-11 flex-1 items-center justify-center rounded-[12px] bg-[#f2f2f7] px-4 text-[15px] font-semibold text-[#1d1d1f]"
              onClick={onClose}
            >
              Ləğv et
            </button>
            <button
              type="submit"
              disabled={busy}
              className="inline-flex min-h-11 flex-1 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white disabled:opacity-50"
            >
              {busy ? "Saxlanır…" : mode === "new" ? "Operator yarat" : "Kursa bağla"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

function OperatorDetailModal({
  courseId,
  operator,
  courseMenuPermissions,
  apiDates,
  onClose,
}: {
  courseId: number;
  operator: CourseOperatorSalesOverviewItem;
  courseMenuPermissions: string[];
  apiDates: { date_from?: string; date_to?: string };
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const [tab, setTab] = useState<DetailTab>("sales");
  const [menus, setMenus] = useState<string[]>(operator.menu_permissions);
  const [fullName, setFullName] = useState(operator.full_name);
  const [email, setEmail] = useState(operator.email);
  const [phone, setPhone] = useState(operator.phone ?? "");
  const [password, setPassword] = useState("");
  const [password2, setPassword2] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [okMsg, setOkMsg] = useState<string | null>(null);

  useEffect(() => {
    setMenus(operator.menu_permissions);
    setFullName(operator.full_name);
    setEmail(operator.email);
    setPhone(operator.phone ?? "");
    setPassword("");
    setPassword2("");
    setError(null);
    setOkMsg(null);
  }, [operator]);

  const salesQ = useQuery({
    queryKey: ["course-operator-sales", courseId, operator.user_id, apiDates],
    queryFn: () => listCourseOperatorSales(courseId, operator.user_id, apiDates),
    enabled: tab === "sales",
  });

  const invalidate = async () => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["course-operators-sales-overview", courseId] }),
      qc.invalidateQueries({ queryKey: ["course-staff", courseId] }),
      qc.invalidateQueries({ queryKey: ["course-operators", courseId] }),
    ]);
  };

  const menusMut = useMutation({
    mutationFn: () => updateCourseStaff(courseId, operator.user_id, { menu_permissions: menus }),
    onSuccess: async () => {
      await invalidate();
      setError(null);
      setOkMsg("Menyular yadda saxlandı.");
    },
    onError: (e) => {
      setOkMsg(null);
      setError(errMsg(e));
    },
  });

  const profileMut = useMutation({
    mutationFn: () =>
      updateCourseStaff(courseId, operator.user_id, {
        full_name: fullName.trim(),
        email: email.trim(),
        phone: phone.trim() || null,
      }),
    onSuccess: async () => {
      await invalidate();
      setError(null);
      setOkMsg("Profil yeniləndi.");
    },
    onError: (e) => {
      setOkMsg(null);
      setError(errMsg(e));
    },
  });

  const pwMut = useMutation({
    mutationFn: () => resetCourseStaffPassword(courseId, operator.user_id, password),
    onSuccess: () => {
      setPassword("");
      setPassword2("");
      setError(null);
      setOkMsg("Şifrə yeniləndi.");
    },
    onError: (e) => {
      setOkMsg(null);
      setError(errMsg(e));
    },
  });

  const detachMut = useMutation({
    mutationFn: () => detachCourseOperator(courseId, operator.user_id),
    onSuccess: async () => {
      await invalidate();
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
        className="max-h-[92vh] w-full overflow-y-auto rounded-t-[20px] bg-white p-5 shadow-xl sm:max-w-2xl sm:rounded-[20px] sm:p-6"
        onClick={(ev) => ev.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-labelledby="op-detail-title"
      >
        <div className="mb-4 flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className={hig.kicker}>Operator</p>
            <h2 id="op-detail-title" className="truncate text-[22px] font-semibold text-[#1d1d1f]">
              {operator.full_name}
            </h2>
            <p className="text-[13px] text-[#6e6e73]">
              {operator.email}
              {operator.phone ? ` · ${operator.phone}` : ""}
            </p>
          </div>
          <button type="button" className="min-h-11 min-w-11 text-[#6e6e73]" onClick={onClose} aria-label="Bağla">
            ✕
          </button>
        </div>

        <div className="mb-5 grid grid-cols-3 gap-2 rounded-[14px] bg-[#f2f2f7] px-4 py-3">
          <div>
            <p className="text-[11px] font-medium uppercase tracking-[0.04em] text-[#86868b]">Şagird</p>
            <p className="mt-0.5 text-[18px] font-semibold tabular-nums text-[#1d1d1f]">{operator.students_count}</p>
          </div>
          <div>
            <p className="text-[11px] font-medium uppercase tracking-[0.04em] text-[#86868b]">Bilet</p>
            <p className="mt-0.5 text-[18px] font-semibold tabular-nums text-[#1d1d1f]">{operator.tickets}</p>
          </div>
          <div>
            <p className="text-[11px] font-medium uppercase tracking-[0.04em] text-[#86868b]">Gəlir</p>
            <p className="mt-0.5 text-[16px] font-semibold tabular-nums text-[#1d1d1f]">{money(operator.revenue)}</p>
          </div>
        </div>

        <div className="mb-5 inline-flex w-full rounded-[12px] bg-[#e8e8ed] p-1 text-[14px] font-semibold">
          {(
            [
              ["sales", "Satışlar"],
              ["menus", "Menyular"],
              ["profile", "Profil və şifrə"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => {
                setTab(id);
                setError(null);
                setOkMsg(null);
              }}
              className={`min-h-9 flex-1 rounded-[9px] transition ${
                tab === id ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {tab === "sales" ? (
          salesQ.isLoading ? (
            <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
          ) : (salesQ.data ?? []).length === 0 ? (
            <EmptyState
              title="Satış yoxdur"
              description="Seçilmiş tarix aralığında bu operatorun təsdiqlənmiş bilet satışı yoxdur."
            />
          ) : (
            <div className="overflow-x-auto rounded-[14px] border border-[rgb(60_60_67/0.12)]">
              <table className="min-w-full text-left text-[14px]">
                <thead>
                  <tr className="border-b border-[#f2f2f7] bg-[#f9f9fb] text-[11px] font-medium uppercase tracking-[0.04em] text-[#86868b]">
                    <th className="px-4 py-2.5">Tarix</th>
                    <th className="px-4 py-2.5">Şagird</th>
                    <th className="px-4 py-2.5">İmtahan</th>
                    <th className="px-4 py-2.5 text-right">Məbləğ</th>
                  </tr>
                </thead>
                <tbody>
                  {(salesQ.data ?? []).map((row) => (
                    <tr key={row.order_id} className="border-t border-[#f2f2f7]">
                      <td className="whitespace-nowrap px-4 py-2.5 text-[#6e6e73]">
                        {formatDateTime(row.created_at)}
                      </td>
                      <td className="px-4 py-2.5 font-medium text-[#1d1d1f]">
                        {row.buyer_name}
                        {row.buyer_phone ? (
                          <span className="block text-[12px] font-normal text-[#6e6e73]">{row.buyer_phone}</span>
                        ) : null}
                      </td>
                      <td className="px-4 py-2.5 text-[#1d1d1f]">{row.exam_title || row.ticket_title}</td>
                      <td className="whitespace-nowrap px-4 py-2.5 text-right font-semibold tabular-nums text-[#1d1d1f]">
                        {row.amount.toFixed(2)} {row.currency}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        ) : null}

        {tab === "menus" ? (
          <div className="space-y-4">
            <CourseMenuPermissionsField
              value={menus}
              onChange={setMenus}
              allowedKeys={courseMenuPermissions}
              disabled={menusMut.isPending}
              description="Operator yalnız sizin ona açdığınız menyuları görür. İdarə paneli həmişə açıqdır."
            />
            <button
              type="button"
              disabled={menusMut.isPending}
              onClick={() => menusMut.mutate()}
              className="inline-flex min-h-11 w-full items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white disabled:opacity-50"
            >
              {menusMut.isPending ? "Saxlanır…" : "Menyuları yadda saxla"}
            </button>
          </div>
        ) : null}

        {tab === "profile" ? (
          <div className="space-y-6">
            <form
              className="space-y-3"
              onSubmit={(e) => {
                e.preventDefault();
                setError(null);
                setOkMsg(null);
                if (!fullName.trim() || !email.trim()) {
                  setError("Ad və e-poçt mütləqdir");
                  return;
                }
                profileMut.mutate();
              }}
            >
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
                disabled={profileMut.isPending}
                className="inline-flex min-h-11 w-full items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white disabled:opacity-50"
              >
                {profileMut.isPending ? "Saxlanır…" : "Profili yadda saxla"}
              </button>
            </form>

            <form
              className="space-y-3 border-t border-[rgb(60_60_67/0.12)] pt-5"
              onSubmit={(e) => {
                e.preventDefault();
                setError(null);
                setOkMsg(null);
                if (password.length < 6) {
                  setError("Şifrə ən azı 6 simvol olmalıdır");
                  return;
                }
                if (password !== password2) {
                  setError("Şifrələr eyni deyil");
                  return;
                }
                pwMut.mutate();
              }}
            >
              <p className="text-[15px] font-semibold text-[#1d1d1f]">Şifrəni sıfırla</p>
              <input
                type="password"
                autoComplete="new-password"
                placeholder="Yeni şifrə (min. 6)"
                className={fieldClass}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                minLength={6}
              />
              <input
                type="password"
                autoComplete="new-password"
                placeholder="Şifrə təkrarı"
                className={fieldClass}
                value={password2}
                onChange={(e) => setPassword2(e.target.value)}
                minLength={6}
              />
              <button
                type="submit"
                disabled={pwMut.isPending || password.length < 6}
                className="inline-flex min-h-11 w-full items-center justify-center rounded-[12px] bg-[#1d1d1f] px-4 text-[15px] font-semibold text-white disabled:opacity-50"
              >
                {pwMut.isPending ? "Yenilənir…" : "Şifrəni dəyiş"}
              </button>
            </form>

            <div className="border-t border-[rgb(60_60_67/0.12)] pt-4">
              <button
                type="button"
                disabled={detachMut.isPending}
                onClick={() => {
                  if (window.confirm(`${operator.full_name} kursdan çıxarılsın?`)) {
                    detachMut.mutate();
                  }
                }}
                className="inline-flex min-h-11 w-full items-center justify-center rounded-[12px] bg-[#ff3b30]/10 px-4 text-[15px] font-semibold text-[#ff3b30] disabled:opacity-50"
              >
                {detachMut.isPending ? "Çıxarılır…" : "Operatoru kursdan çıxar"}
              </button>
            </div>
          </div>
        ) : null}

        {okMsg ? <p className="mt-4 text-[14px] text-[#248a3d]">{okMsg}</p> : null}
        {error ? <p className="mt-4 text-[14px] text-[#ff3b30]">{error}</p> : null}
      </div>
    </div>
  );
}

export default function ManagerOperatorsPage() {
  const qc = useQueryClient();
  const user = useAuthStore((s) => s.user);
  const canManage = user?.role === "manager" || user?.role === "admin";
  const [selectedCourseId, setSelectedCourseId] = useState<number | null>(null);
  const [search, setSearch] = useState("");
  const [sortBySales, setSortBySales] = useState(true);
  const [view, setView] = useState<ViewMode>(readViewMode);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(() => new Set());
  const [createOpen, setCreateOpen] = useState(false);
  const [activeOperatorId, setActiveOperatorId] = useState<number | null>(null);
  const [params, setParams] = useSearchParams();
  const period = periodFromSearchParams(params);
  const setPeriod = (next: SalesPeriodRange) => {
    setParams((prev) => applyPeriodToSearchParams(prev, next), { replace: true });
  };
  const apiDates = periodToApiParams(period);

  useEffect(() => {
    try {
      localStorage.setItem(VIEW_KEY, view);
    } catch {
      /* ignore */
    }
  }, [view]);

  const coursesQ = useQuery({
    queryKey: ["courses"],
    queryFn: listCourses,
    enabled: canManage,
  });

  const courses = coursesQ.data ?? [];

  useEffect(() => {
    if (courses.length === 0) return;
    if (selectedCourseId == null || !courses.some((c) => c.id === selectedCourseId)) {
      setSelectedCourseId(courses[0]!.id);
    }
  }, [courses, selectedCourseId]);

  const activeCourse = courses.find((c) => c.id === selectedCourseId) ?? courses[0] ?? null;
  const courseId = activeCourse?.id ?? null;
  const courseMenuPermissions = activeCourse?.menu_permissions ?? [];

  const overviewQ = useQuery({
    queryKey: ["course-operators-sales-overview", courseId, apiDates],
    queryFn: () => listCourseOperatorsSalesOverview(courseId as number, apiDates),
    enabled: canManage && courseId != null,
  });

  const operators = overviewQ.data ?? [];

  const aggregate = useMemo(() => {
    let students = 0;
    let tickets = 0;
    let revenue = 0;
    for (const op of operators) {
      students += op.students_count;
      tickets += op.tickets;
      revenue += op.revenue;
    }
    return { total: operators.length, students, tickets, revenue };
  }, [operators]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    let list = operators.filter((op) => {
      if (!q) return true;
      return (
        op.full_name.toLowerCase().includes(q) ||
        op.email.toLowerCase().includes(q) ||
        (op.phone ?? "").toLowerCase().includes(q)
      );
    });
    if (sortBySales) {
      list = [...list].sort((a, b) => b.tickets - a.tickets || a.full_name.localeCompare(b.full_name));
    } else {
      list = [...list].sort((a, b) => a.full_name.localeCompare(b.full_name));
    }
    return list;
  }, [operators, search, sortBySales]);

  const existingIds = useMemo(() => new Set(operators.map((o) => o.user_id)), [operators]);
  const activeOperator = useMemo(
    () => operators.find((o) => o.user_id === activeOperatorId) ?? null,
    [operators, activeOperatorId],
  );

  const toggleOne = (id: number) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const allFilteredSelected =
    filtered.length > 0 && filtered.every((op) => selectedIds.has(op.user_id));

  const toggleAllFiltered = () => {
    setSelectedIds((prev) => {
      if (filtered.length > 0 && filtered.every((op) => prev.has(op.user_id))) {
        const next = new Set(prev);
        filtered.forEach((op) => next.delete(op.user_id));
        return next;
      }
      const next = new Set(prev);
      filtered.forEach((op) => next.add(op.user_id));
      return next;
    });
  };

  const bulkDetachMut = useMutation({
    mutationFn: async (ids: number[]) => {
      if (courseId == null) return;
      for (const uid of ids) {
        await detachCourseOperator(courseId, uid);
      }
    },
    onSuccess: async () => {
      setSelectedIds(new Set());
      if (courseId != null) {
        await Promise.all([
          qc.invalidateQueries({ queryKey: ["course-operators-sales-overview", courseId] }),
          qc.invalidateQueries({ queryKey: ["course-staff", courseId] }),
          qc.invalidateQueries({ queryKey: ["course-operators", courseId] }),
        ]);
      }
    },
  });

  if (!canManage) {
    return <Navigate to="/" replace />;
  }

  return (
    <div className="page-container-wide space-y-6 pb-8">
      {createOpen && courseId != null ? (
        <CreateOperatorModal
          courseId={courseId}
          courseMenuPermissions={courseMenuPermissions}
          existingOperatorIds={existingIds}
          onClose={() => setCreateOpen(false)}
        />
      ) : null}

      {activeOperator && courseId != null ? (
        <OperatorDetailModal
          courseId={courseId}
          operator={activeOperator}
          courseMenuPermissions={courseMenuPermissions}
          apiDates={apiDates}
          onClose={() => setActiveOperatorId(null)}
        />
      ) : null}

      <PageHeader
        title="Operatorlar"
        subtitle="Satış, şagirdlər və menyular — ətraflı ayarlar operatorun içindədir."
        action={
          <div className="flex flex-wrap items-center gap-2">
            {courses.length > 1 && activeCourse ? (
              <select
                className="min-h-11 rounded-[12px] bg-[#e8e8ed] px-3 text-[15px] font-medium text-[#1d1d1f]"
                value={activeCourse.id}
                onChange={(e) => {
                  setSelectedCourseId(Number(e.target.value));
                  setSelectedIds(new Set());
                }}
              >
                {courses.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            ) : null}
            {activeCourse ? (
              <Link
                to={`/courses/${activeCourse.id}`}
                className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-semibold text-[#1d1d1f] hover:bg-[#dcdce2]"
              >
                Kurs paneli
              </Link>
            ) : null}
            {activeCourse ? (
              <button
                type="button"
                onClick={() => setCreateOpen(true)}
                className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white hover:bg-[#0066d6]"
              >
                Yeni operator
              </button>
            ) : null}
          </div>
        }
      />

      <SalesPeriodPicker value={period} onChange={setPeriod} />

      <div className={`${hig.card} grid grid-cols-2 divide-x divide-[rgb(60_60_67/0.12)] sm:grid-cols-4`}>
        <QuietStat label="Operator" value={aggregate.total} />
        <QuietStat label="Şagird" value={aggregate.students} />
        <QuietStat label="Bilet" value={aggregate.tickets} />
        <QuietStat label="Gəlir" value={money(aggregate.revenue)} />
      </div>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <input
          type="search"
          placeholder="Operator axtar…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className={`${fieldClass} max-w-md`}
        />
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            className={`min-h-11 rounded-[12px] px-3 text-[15px] font-semibold ${
              sortBySales ? "bg-[#007aff] text-white" : "bg-[#e8e8ed] text-[#1d1d1f]"
            }`}
            onClick={() => setSortBySales((v) => !v)}
          >
            Ən çox satan
          </button>
          <ViewToggle value={view} onChange={setView} />
        </div>
      </div>

      {filtered.length > 0 ? (
        <div className="flex flex-wrap items-center gap-3 rounded-[12px] bg-[#f2f2f7] px-4 py-3">
          <label className="inline-flex items-center gap-2 text-[14px] text-[#1d1d1f]">
            <input
              type="checkbox"
              className="h-5 w-5 accent-[#007aff]"
              checked={allFilteredSelected}
              onChange={toggleAllFiltered}
            />
            Hamısını seç
          </label>
          <span className="text-[13px] text-[#6e6e73]">{selectedIds.size} seçildi</span>
          <button
            type="button"
            className="ml-auto inline-flex min-h-10 items-center justify-center rounded-[10px] bg-[#ff3b30] px-3 text-[14px] font-semibold text-white disabled:opacity-40"
            disabled={selectedIds.size === 0 || bulkDetachMut.isPending}
            onClick={() => {
              const ids = Array.from(selectedIds);
              if (ids.length === 0) return;
              if (window.confirm(`${ids.length} operator kursdan çıxarılsın?`)) {
                bulkDetachMut.mutate(ids);
              }
            }}
          >
            {bulkDetachMut.isPending ? "Çıxarılır…" : "Seçilənləri çıxar"}
          </button>
        </div>
      ) : null}

      {coursesQ.isLoading || overviewQ.isLoading ? (
        <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
      ) : !activeCourse ? (
        <EmptyState
          title="Kurs tapılmadı"
          description="Operator yaratmaq üçün hesabınıza bağlı aktiv kurs olmalıdır."
        />
      ) : filtered.length === 0 ? (
        <EmptyState
          title="Operator yoxdur"
          description="«Yeni operator» düyməsi ilə özünüzə tabe operator yaradın və menyularını açın."
        />
      ) : view === "cards" ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {filtered.map((op) => (
            <OperatorCard
              key={op.user_id}
              op={op}
              courseMenuCount={courseMenuPermissions.length}
              selected={selectedIds.has(op.user_id)}
              onToggle={() => toggleOne(op.user_id)}
              onOpen={() => setActiveOperatorId(op.user_id)}
            />
          ))}
        </div>
      ) : (
        <div className={`${hig.card} overflow-x-auto`}>
          <table className="min-w-full text-left text-[15px]">
            <thead>
              <tr className="border-b border-[#f2f2f7] text-[12px] font-medium uppercase tracking-[0.04em] text-[#86868b]">
                <th className="w-12 px-5 py-3 font-medium" />
                <th className="px-5 py-3 font-medium">Operator</th>
                <th className="px-5 py-3 font-medium">Menyular</th>
                <th className="px-5 py-3 font-medium text-right">Şagird</th>
                <th className="px-5 py-3 font-medium text-right">Bilet</th>
                <th className="px-5 py-3 font-medium text-right">Gəlir</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((op) => (
                <tr key={op.user_id} className="border-t border-[#f2f2f7]">
                  <td className="px-5 py-3">
                    <input
                      type="checkbox"
                      className="h-5 w-5 accent-[#007aff]"
                      checked={selectedIds.has(op.user_id)}
                      onChange={() => toggleOne(op.user_id)}
                      aria-label={`${op.full_name} seç`}
                    />
                  </td>
                  <td className="px-5 py-3">
                    <button
                      type="button"
                      onClick={() => setActiveOperatorId(op.user_id)}
                      className="text-left font-medium text-[#007aff] hover:underline"
                    >
                      {op.full_name}
                    </button>
                    <p className="text-[12px] text-[#6e6e73]">{op.email}</p>
                  </td>
                  <td className="px-5 py-3 text-[13px] text-[#6e6e73]">
                    {op.menu_permissions.length} / {courseMenuPermissions.length}
                  </td>
                  <td className="px-5 py-3 text-right tabular-nums text-[#1d1d1f]">{op.students_count}</td>
                  <td className="px-5 py-3 text-right tabular-nums text-[#1d1d1f]">{op.tickets}</td>
                  <td className="px-5 py-3 text-right font-semibold tabular-nums text-[#1d1d1f]">
                    {money(op.revenue)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
