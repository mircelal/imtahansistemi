import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link } from "react-router-dom";
import axios from "axios";
import {
  createAdminUser,
  deleteUser,
  listUsers,
  setUserPassword,
  listUsersActivity,
  type AdminUser,
  type UserActivityCategory,
} from "../../api/users";
import SalesPeriodPicker from "../../components/sales/SalesPeriodPicker";
import { periodToApiParams, type SalesPeriodRange } from "../../components/sales/salesPeriod";
import UserActivityTimeline from "../../components/UserActivityTimeline";
import UsersMap from "./UsersMap";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import Card from "../../components/ui/Card";
import PageHeader from "../../components/ui/PageHeader";
import { getRoleLabel, type UserRole } from "../../design/tokens";
import { useAuthStore } from "../../store/authStore";
import { formatDate } from "../../utils/dateFormat";

type FormValues = {
  email: string;
  full_name: string;
  password: string;
  role: "admin" | "operator" | "teacher";
};

function errMsg(e: unknown): string {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data as { detail?: string } | undefined;
    if (typeof d?.detail === "string") return d.detail;
  }
  return "Xəta baş verdi.";
}

function toUserRole(role: string): UserRole {
  return (["admin", "manager", "operator", "teacher", "student"].includes(role) ? role : "operator") as UserRole;
}

export default function AdminUsersPage() {
  const queryClient = useQueryClient();
  const currentUserId = useAuthStore((s) => s.user?.id);
  const [viewTab, setViewTab] = useState<"users" | "activity" | "map">("users");
  const [activityUserId, setActivityUserId] = useState<string>("");
  const [activityCategory, setActivityCategory] = useState<UserActivityCategory | "all">("all");
  const [activityPeriod, setActivityPeriod] = useState<SalesPeriodRange>({ key: "7d" });
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
  const [passwordUserId, setPasswordUserId] = useState<number | null>(null);
  const [newPassword, setNewPassword] = useState("");
  const [shownPassword, setShownPassword] = useState<string | null>(null);
  const { register, handleSubmit, reset } = useForm<FormValues>({
    defaultValues: { role: "operator" }
  });

  const usersQuery = useQuery({ queryKey: ["admin-users"], queryFn: listUsers });
  const activityDates = periodToApiParams(activityPeriod);
  const activityQuery = useQuery({
    queryKey: ["admin-users-activity", activityUserId, activityCategory, activityDates],
    queryFn: () =>
      listUsersActivity({
        user_id: activityUserId ? Number(activityUserId) : undefined,
        category: activityCategory === "all" ? undefined : activityCategory,
        ...activityDates,
        limit: 200,
      }),
    enabled: viewTab === "activity",
  });

  const openUserActivity = (userId: number) => {
    setActivityUserId(String(userId));
    setActivityCategory("all");
    setViewTab("activity");
  };

  const createMut = useMutation({
    mutationFn: createAdminUser,
    onSuccess: async () => {
      reset({ email: "", full_name: "", password: "", role: "operator" });
      await queryClient.invalidateQueries({ queryKey: ["admin-users"] });
    }
  });
  const passwordMut = useMutation({
    mutationFn: ({ userId, password }: { userId: number; password: string }) => setUserPassword(userId, password),
    onSuccess: (_data, vars) => {
      setShownPassword(vars.password);
      setNewPassword("");
    },
  });
  const deleteMut = useMutation({
    mutationFn: deleteUser,
    onSuccess: async (_data, userId) => {
      setSelectedIds((prev) => {
        const next = new Set(prev);
        next.delete(userId);
        return next;
      });
      await queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      await queryClient.invalidateQueries({ queryKey: ["students"] });
    }
  });
  const bulkDeleteMut = useMutation({
    mutationFn: async (ids: number[]) => {
      const errors: string[] = [];
      const users = usersQuery.data ?? [];
      for (const id of ids) {
        try {
          await deleteUser(id);
        } catch (err) {
          const name = users.find((u) => u.id === id)?.full_name ?? `#${id}`;
          errors.push(`«${name}»: ${errMsg(err)}`);
        }
      }
      if (errors.length) throw new Error(errors.join("\n"));
    },
    onSuccess: async () => {
      setSelectedIds(new Set());
      await queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      await queryClient.invalidateQueries({ queryKey: ["students"] });
    },
    onError: () => {
      void queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      void queryClient.invalidateQueries({ queryKey: ["students"] });
    }
  });

  const staffUsers = (usersQuery.data ?? []).filter((u) => u.role !== "student");
  const studentUsers = (usersQuery.data ?? []).filter((u) => u.role === "student");
  const busy = deleteMut.isPending || bulkDeleteMut.isPending;

  const canSelect = (user: AdminUser) => user.id !== currentUserId;

  const toggleOne = (id: number) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const selectableIds = (rows: AdminUser[]) => rows.filter(canSelect).map((u) => u.id);

  const allSelected = (rows: AdminUser[]) => {
    const ids = selectableIds(rows);
    return ids.length > 0 && ids.every((id) => selectedIds.has(id));
  };

  const toggleAll = (rows: AdminUser[]) => {
    const ids = selectableIds(rows);
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (ids.length > 0 && ids.every((id) => next.has(id))) ids.forEach((id) => next.delete(id));
      else ids.forEach((id) => next.add(id));
      return next;
    });
  };

  const confirmBulkDelete = () => {
    const ids = Array.from(selectedIds).filter((id) => id !== currentUserId);
    if (ids.length === 0) return;
    if (window.confirm(`${ids.length} hesab silinsin?`)) bulkDeleteMut.mutate(ids);
  };

  return (
    <div className="page-container">
      <PageHeader
        title="İstifadəçilər"
        subtitle="İşçi hesabları və sistemdəki bütün istifadəçilərin fəaliyyət jurnalı."
      />

      <div className="inline-flex rounded-[12px] bg-[#e8e8ed] p-1 text-[14px] font-semibold">
        <button
          type="button"
          onClick={() => setViewTab("users")}
          className={`min-h-10 rounded-[9px] px-4 transition ${
            viewTab === "users" ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
          }`}
        >
          İstifadəçilər
        </button>
        <button
          type="button"
          onClick={() => setViewTab("activity")}
          className={`min-h-10 rounded-[9px] px-4 transition ${
            viewTab === "activity" ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
          }`}
        >
          Fəaliyyət jurnalı
        </button>
        <button
          type="button"
          onClick={() => setViewTab("map")}
          className={`min-h-10 rounded-[9px] px-4 transition ${
            viewTab === "map" ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
          }`}
        >
          Xəritə
        </button>
      </div>

      {viewTab === "map" ? (
        <UsersMap onOpenUser={openUserActivity} />
      ) : viewTab === "activity" ? (
        <div className="space-y-4">
          <SalesPeriodPicker value={activityPeriod} onChange={setActivityPeriod} />
          <div className="flex flex-wrap items-center gap-3">
            <select
              className="min-h-11 rounded-[12px] bg-[#e8e8ed] px-3.5 text-[15px] text-[#1d1d1f]"
              value={activityUserId}
              onChange={(e) => setActivityUserId(e.target.value)}
            >
              <option value="">Bütün istifadəçilər</option>
              {(usersQuery.data ?? []).map((u) => (
                <option key={u.id} value={u.id}>
                  {u.full_name} ({getRoleLabel(u.role)}) — {u.email}
                </option>
              ))}
            </select>
            {activityUserId ? (
              <button
                type="button"
                onClick={() => setActivityUserId("")}
                className="text-[14px] font-medium text-[#007aff]"
              >
                Hamısını göstər
              </button>
            ) : null}
          </div>
          <UserActivityTimeline
            items={activityQuery.data ?? []}
            isLoading={activityQuery.isLoading}
            category={activityCategory}
            onCategoryChange={setActivityCategory}
            showUser={!activityUserId}
          />
        </div>
      ) : (
        <>

      <details className="group overflow-hidden rounded-[20px] bg-white shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
        <summary className="cursor-pointer list-none px-5 py-4 text-[17px] font-semibold text-[#1d1d1f] marker:content-none [&::-webkit-details-marker]:hidden">
          Yeni işçi hesabı
        </summary>
        <form
          className="grid gap-4 border-t border-[rgb(60_60_67/0.12)] px-5 pb-5 pt-4 sm:grid-cols-2"
          onSubmit={handleSubmit((v) => {
            createMut.mutate({
              email: v.email,
              full_name: v.full_name,
              password: v.password,
              role: v.role
            });
          })}
        >
          <div className="sm:col-span-2">
            <label className="hig-label">Tam ad</label>
            <input className="hig-input" {...register("full_name", { required: true })} />
          </div>
          <div>
            <label className="hig-label">E-poçt</label>
            <input type="email" autoComplete="off" className="hig-input" {...register("email", { required: true })} />
          </div>
          <div>
            <label className="hig-label">Şifrə</label>
            <input
              type="password"
              autoComplete="new-password"
              className="hig-input"
              {...register("password", { required: true, minLength: 6 })}
            />
          </div>
          <div>
            <label className="hig-label">Rol</label>
            <select className="hig-input" {...register("role", { required: true })}>
              <option value="operator">Operator</option>
              <option value="teacher">Müəllim</option>
              <option value="admin">Administrator</option>
            </select>
          </div>
          <div className="flex items-end sm:col-span-2">
            <Button type="submit" disabled={createMut.isPending}>
              {createMut.isPending ? "Gözləyin…" : "Əlavə et"}
            </Button>
          </div>
        </form>
        {createMut.isError ? <p className="px-5 pb-4 text-[15px] text-[#ff3b30]">{errMsg(createMut.error)}</p> : null}
      </details>

      {selectedIds.size > 0 ? (
        <div className="flex flex-wrap items-center gap-3 rounded-[12px] bg-[#f2f2f7] px-4 py-3">
          <span className="text-[13px] text-[#6e6e73]">{selectedIds.size} seçildi</span>
          <button
            type="button"
            className="ml-auto inline-flex min-h-10 items-center justify-center rounded-[10px] bg-[#ff3b30] px-3 text-[14px] font-semibold text-white disabled:opacity-40"
            disabled={busy}
            onClick={confirmBulkDelete}
          >
            {bulkDeleteMut.isPending ? "Silinir…" : "Seçilənləri sil"}
          </button>
        </div>
      ) : null}

      <Card padding="none">
        <div className="px-5 py-4">
          <h2 className="text-[17px] font-semibold text-[#1d1d1f]">İşçi hesabları</h2>
        </div>
        {usersQuery.isLoading ? (
          <div className="space-y-2 p-6">
            {[1, 2, 3].map((i) => (
              <div key={i} className="h-12 animate-pulse rounded-[12px] bg-[#e8e8ed]" />
            ))}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="table-base">
              <thead className="table-head">
                <tr>
                  <th className="w-12 px-5 py-2.5">
                    <input
                      type="checkbox"
                      className="h-5 w-5 accent-[#007aff]"
                      checked={allSelected(staffUsers)}
                      onChange={() => toggleAll(staffUsers)}
                      aria-label="İşçi hesablarının hamısını seç"
                    />
                  </th>
                  <th className="px-5 py-2.5">ID</th>
                  <th className="px-5 py-2.5">Ad</th>
                  <th className="px-5 py-2.5">E-poçt</th>
                  <th className="px-5 py-2.5">Rol</th>
                  <th className="px-5 py-2.5">Yaradılıb</th>
                  <th className="px-5 py-2.5" />
                </tr>
              </thead>
              <tbody>
                {staffUsers.map((u) => (
                  <tr key={u.id} className="border-t border-[rgb(60_60_67/0.12)]">
                    <td className="px-5 py-3">
                      <input
                        type="checkbox"
                        className="h-5 w-5 accent-[#007aff]"
                        checked={selectedIds.has(u.id)}
                        disabled={!canSelect(u) || busy}
                        onChange={() => toggleOne(u.id)}
                        aria-label={`${u.full_name} seç`}
                      />
                    </td>
                    <td className="px-5 py-3 font-mono text-[13px] text-[#6e6e73]">{u.id}</td>
                    <td className="px-5 py-3 font-medium text-[#1d1d1f]">{u.full_name}</td>
                    <td className="px-5 py-3 text-[#1d1d1f]">{u.email}</td>
                    <td className="px-5 py-3">
                      <Badge role={toUserRole(u.role)}>{getRoleLabel(u.role)}</Badge>
                    </td>
                    <td className="whitespace-nowrap px-5 py-3 text-[#6e6e73]">
                      {formatDate(u.created_at)}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3 text-right">
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        className="mr-1 text-[#007aff] hover:bg-[#007aff]/10"
                        onClick={() => openUserActivity(u.id)}
                      >
                        Hərəkətlər
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        className="mr-1 text-[#007aff] hover:bg-[#007aff]/10"
                        onClick={() => {
                          setPasswordUserId(u.id);
                          setNewPassword("");
                          setShownPassword(null);
                          passwordMut.reset();
                        }}
                      >
                        Şifrə
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        className="text-[#ff3b30] hover:bg-[#ff3b30]/10 hover:text-[#d70015]"
                        disabled={busy}
                        onClick={() => {
                          if (window.confirm(`${u.full_name} silinsin?`)) deleteMut.mutate(u.id);
                        }}
                      >
                        Sil
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {studentUsers.length > 0 && (
        <Card padding="none">
          <div className="px-5 py-4">
            <h2 className="text-[17px] font-semibold text-[#1d1d1f]">Şagird kabinetləri</h2>
            <p className="mt-1 text-[13px] text-[#6e6e73]">
              Yeni kabinetlər{" "}
              <Link to="/students" className="font-medium text-[#007aff]">
                Şagirdlər
              </Link>{" "}
              səhifəsində yaradılır; burada siyahı, şifrə və silmə.
            </p>
          </div>
          <div className="overflow-x-auto">
            <table className="table-base">
              <thead className="table-head">
                <tr>
                  <th className="w-12 px-5 py-2.5">
                    <input
                      type="checkbox"
                      className="h-5 w-5 accent-[#007aff]"
                      checked={allSelected(studentUsers)}
                      onChange={() => toggleAll(studentUsers)}
                      aria-label="Şagird kabinetlərinin hamısını seç"
                    />
                  </th>
                  <th className="px-5 py-2.5">E-poçt</th>
                  <th className="px-5 py-2.5">Ad</th>
                  <th className="px-5 py-2.5">Qeydiyyat ID</th>
                  <th className="px-5 py-2.5" />
                </tr>
              </thead>
              <tbody>
                {studentUsers.map((u) => (
                  <tr key={u.id} className="border-t border-[rgb(60_60_67/0.12)]">
                    <td className="px-5 py-3">
                      <input
                        type="checkbox"
                        className="h-5 w-5 accent-[#007aff]"
                        checked={selectedIds.has(u.id)}
                        disabled={!canSelect(u) || busy}
                        onChange={() => toggleOne(u.id)}
                        aria-label={`${u.full_name} seç`}
                      />
                    </td>
                    <td className="px-5 py-3 text-[#1d1d1f]">{u.email}</td>
                    <td className="px-5 py-3 font-medium text-[#1d1d1f]">{u.full_name}</td>
                    <td className="px-5 py-3 font-mono text-[13px] text-[#6e6e73]">
                      {u.linked_student_id != null ? `#${u.linked_student_id}` : "—"}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3 text-right">
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        className="mr-1 text-[#007aff] hover:bg-[#007aff]/10"
                        onClick={() => openUserActivity(u.id)}
                      >
                        Hərəkətlər
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        className="mr-1 text-[#007aff] hover:bg-[#007aff]/10"
                        onClick={() => {
                          setPasswordUserId(u.id);
                          setNewPassword("");
                          setShownPassword(null);
                          passwordMut.reset();
                        }}
                      >
                        Şifrə
                      </Button>
                      {u.linked_student_id != null ? (
                        <Link
                          to={`/students?student=${u.linked_student_id}`}
                          className="mr-3 text-[15px] font-medium text-[#007aff]"
                        >
                          Detallı bax
                        </Link>
                      ) : null}
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        className="text-[#ff3b30] hover:bg-[#ff3b30]/10 hover:text-[#d70015]"
                        disabled={busy}
                        onClick={() => {
                          if (window.confirm(`${u.email} kabineti silinsin?`)) deleteMut.mutate(u.id);
                        }}
                      >
                        Sil
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {passwordUserId != null ? (
        <Card>
          <p className="text-[17px] font-semibold text-[#1d1d1f]">
            Şifrə — {(usersQuery.data ?? []).find((u) => u.id === passwordUserId)?.full_name ?? `#${passwordUserId}`}
          </p>
          <p className="mt-1 text-[13px] text-[#6e6e73]">
            {(usersQuery.data ?? []).find((u) => u.id === passwordUserId)?.email}
          </p>
          <p className="mt-2 text-[13px] text-[#6e6e73]">Köhnə şifrə saxlanılmır. Yeni şifrə yazın, sonra onu burada görəcəksiniz.</p>
          <form
            className="mt-3 flex flex-col gap-3 sm:flex-row"
            onSubmit={(e) => {
              e.preventDefault();
              const password = newPassword.trim();
              if (password.length < 6) return;
              passwordMut.mutate({ userId: passwordUserId, password });
            }}
          >
            <input
              className="hig-input"
              type="text"
              autoComplete="new-password"
              placeholder="Yeni şifrə (min. 6)"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              minLength={6}
            />
            <Button type="submit" disabled={passwordMut.isPending || newPassword.trim().length < 6}>
              {passwordMut.isPending ? "Saxlanır…" : "Şifrəni dəyiş"}
            </Button>
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                setPasswordUserId(null);
                setNewPassword("");
                setShownPassword(null);
              }}
            >
              Bağla
            </Button>
          </form>
          {shownPassword ? (
            <p className="mt-3 text-[15px] text-[#1d1d1f]">
              Yeni şifrə: <span className="font-mono font-semibold">{shownPassword}</span>
            </p>
          ) : null}
          {passwordMut.isError ? <p className="mt-2 text-[15px] text-[#ff3b30]">{errMsg(passwordMut.error)}</p> : null}
        </Card>
      ) : null}

      {deleteMut.isError ? (
        <p className="text-[15px] text-[#ff3b30]">{errMsg(deleteMut.error)}</p>
      ) : null}
      {bulkDeleteMut.isError ? (
        <p className="whitespace-pre-line text-[15px] text-[#ff3b30]">
          {bulkDeleteMut.error instanceof Error ? bulkDeleteMut.error.message : "Hesablar silinmədi"}
        </p>
      ) : null}
        </>
      )}
    </div>
  );
}
