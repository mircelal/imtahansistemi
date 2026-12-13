import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { Link } from "react-router-dom";
import axios from "axios";
import { createAdminUser, deleteUser, listUsers } from "../../api/users";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import Card from "../../components/ui/Card";
import PageHeader from "../../components/ui/PageHeader";
import { getRoleLabel, type UserRole } from "../../design/tokens";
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
  const { register, handleSubmit, reset } = useForm<FormValues>({
    defaultValues: { role: "operator" }
  });

  const usersQuery = useQuery({ queryKey: ["admin-users"], queryFn: listUsers });

  const createMut = useMutation({
    mutationFn: createAdminUser,
    onSuccess: async () => {
      reset({ email: "", full_name: "", password: "", role: "operator" });
      await queryClient.invalidateQueries({ queryKey: ["admin-users"] });
    }
  });
  const deleteMut = useMutation({
    mutationFn: deleteUser,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      await queryClient.invalidateQueries({ queryKey: ["students"] });
    }
  });

  const staffUsers = (usersQuery.data ?? []).filter((u) => u.role !== "student");
  const studentUsers = (usersQuery.data ?? []).filter((u) => u.role === "student");

  return (
    <div className="page-container">
      <PageHeader
        title="İstifadəçilər"
        subtitle="İşçi hesabları. Şagird kabinetləri «Şagirdlər»də yaradılır."
      />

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
                    <td className="px-5 py-3 font-mono text-[13px] text-[#6e6e73]">{u.id}</td>
                    <td className="px-5 py-3 font-medium text-[#1d1d1f]">{u.full_name}</td>
                    <td className="px-5 py-3 text-[#1d1d1f]">{u.email}</td>
                    <td className="px-5 py-3">
                      <Badge role={toUserRole(u.role)}>{getRoleLabel(u.role)}</Badge>
                    </td>
                    <td className="whitespace-nowrap px-5 py-3 text-[#6e6e73]">
                      {formatDate(u.created_at)}
                    </td>
                    <td className="px-5 py-3 text-right">
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        className="text-[#ff3b30] hover:bg-[#ff3b30]/10 hover:text-[#d70015]"
                        disabled={deleteMut.isPending}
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
              səhifəsində yaradılır; burada yalnız siyahı və silmə.
            </p>
          </div>
          <div className="overflow-x-auto">
            <table className="table-base">
              <thead className="table-head">
                <tr>
                  <th className="px-5 py-2.5">E-poçt</th>
                  <th className="px-5 py-2.5">Ad</th>
                  <th className="px-5 py-2.5">Qeydiyyat ID</th>
                  <th className="px-5 py-2.5" />
                </tr>
              </thead>
              <tbody>
                {studentUsers.map((u) => (
                  <tr key={u.id} className="border-t border-[rgb(60_60_67/0.12)]">
                    <td className="px-5 py-3 text-[#1d1d1f]">{u.email}</td>
                    <td className="px-5 py-3 font-medium text-[#1d1d1f]">{u.full_name}</td>
                    <td className="px-5 py-3 font-mono text-[13px] text-[#6e6e73]">
                      {u.linked_student_id != null ? `#${u.linked_student_id}` : "—"}
                    </td>
                    <td className="px-5 py-3 text-right">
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
                        disabled={deleteMut.isPending}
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

      {deleteMut.isError ? (
        <p className="text-[15px] text-[#ff3b30]">{errMsg(deleteMut.error)}</p>
      ) : null}
    </div>
  );
}
