import { useState } from "react";
import axios from "axios";
import Badge from "../ui/Badge";
import { getRoleLabel, type UserRole } from "../../design/tokens";
import { me, updateMe } from "../../api/auth";
import { useAuthStore } from "../../store/authStore";
import UserAvatar from "./UserAvatar";

type SidebarUserCardProps = {
  fullName: string;
  role: string;
  collapsed: boolean;
  onExpand?: () => void;
};

function toUserRole(role: string): UserRole {
  return (["admin", "manager", "operator", "teacher", "student"].includes(role) ? role : "operator") as UserRole;
}

export default function SidebarUserCard({ fullName, role, collapsed, onExpand }: SidebarUserCardProps) {
  const roleKey = toUserRole(role);
  const setUser = useAuthStore((s) => s.setUser);
  const [open, setOpen] = useState(false);
  const [name, setName] = useState(fullName);
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  async function startEdit() {
    if (collapsed) onExpand?.();
    setOpen(true);
    setMsg("");
    try {
      const u = await me();
      setName(u.full_name);
      setEmail(u.email);
      setPhone(u.phone || "");
    } catch {
      setMsg("Məlumat yüklənmədi.");
    }
  }

  async function save() {
    if (name.trim().length < 2 || !email.trim()) {
      setMsg("Ad və e-poçt lazımdır.");
      return;
    }
    setBusy(true);
    setMsg("");
    try {
      const u = await updateMe({ full_name: name.trim(), email: email.trim(), phone: phone.trim() || null });
      setUser(u);
      setOpen(false);
    } catch (err) {
      const detail = axios.isAxiosError(err) ? err.response?.data?.detail : null;
      setMsg(typeof detail === "string" ? detail : "Yadda saxlanmadı.");
    } finally {
      setBusy(false);
    }
  }

  if (collapsed) {
    return (
      <div className="mx-2 mt-3 flex justify-center">
        <button type="button" aria-label="Şəxsi məlumatı redaktə et" onClick={() => void startEdit()}>
          <UserAvatar fullName={fullName} role={role} size="sm" variant="sidebar" />
        </button>
      </div>
    );
  }

  return (
    <div className="mx-2.5 mt-3 shrink-0">
      <div className="flex items-center gap-2.5 rounded-lg bg-white/[0.05] px-2.5 py-2 ring-1 ring-white/[0.06]">
        <UserAvatar fullName={fullName} role={role} size="sm" variant="sidebar" />
        <div className="min-w-0 flex-1">
          <p className="truncate text-[13px] font-semibold leading-tight text-[#f5f5f7]">{fullName}</p>
          <div className="mt-0.5">
            <Badge role={roleKey} surface="dark">
              {getRoleLabel(role)}
            </Badge>
          </div>
        </div>
        <button
          type="button"
          className="shrink-0 text-[11px] font-medium text-white/80 hover:text-white"
          onClick={() => void startEdit()}
        >
          Redaktə
        </button>
      </div>
      {open ? (
        <div className="mt-1.5 space-y-1.5 px-0.5">
          <input className="h-8 w-full rounded-md bg-white/10 px-2 text-[12px] text-white placeholder:text-white/50" placeholder="Ad" value={name} onChange={(e) => setName(e.target.value)} />
          <input className="h-8 w-full rounded-md bg-white/10 px-2 text-[12px] text-white placeholder:text-white/50" placeholder="E-poçt" value={email} onChange={(e) => setEmail(e.target.value)} />
          <input className="h-8 w-full rounded-md bg-white/10 px-2 text-[12px] text-white placeholder:text-white/50" placeholder="Telefon" value={phone} onChange={(e) => setPhone(e.target.value)} />
          <div className="flex gap-1.5">
            <button type="button" className="h-8 flex-1 rounded-md bg-white/15 text-[12px] font-medium text-white" disabled={busy} onClick={() => void save()}>
              {busy ? "Yadda saxlanır…" : "Yadda saxla"}
            </button>
            <button type="button" className="h-8 rounded-md px-2 text-[12px] text-white/70" onClick={() => setOpen(false)}>
              Bağla
            </button>
          </div>
          {msg ? <p className="text-[11px] leading-snug text-white/80">{msg}</p> : null}
        </div>
      ) : null}
    </div>
  );
}
