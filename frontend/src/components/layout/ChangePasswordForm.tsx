import { useState } from "react";
import axios from "axios";
import { changePassword } from "../../api/auth";

export default function ChangePasswordForm({
  collapsed,
  onExpand,
}: {
  collapsed: boolean;
  onExpand?: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  async function save() {
    if (next.length < 8) {
      setMsg("Yeni şifrə ən azı 8 simvol olmalıdır.");
      return;
    }
    if (next !== again) {
      setMsg("Yeni şifrələr eyni deyil.");
      return;
    }
    setBusy(true);
    setMsg("");
    try {
      await changePassword({ current_password: current, new_password: next });
      setCurrent("");
      setNext("");
      setAgain("");
      setMsg("Şifrə dəyişdi. Köhnə şifrə artıq işləmir.");
    } catch (err) {
      const detail = axios.isAxiosError(err) ? err.response?.data?.detail : null;
      setMsg(typeof detail === "string" ? detail : "Şifrə dəyişmədi.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mb-1">
      <button
        type="button"
        aria-label="Şifrəni dəyiş"
        className={`flex h-8 w-full items-center gap-2 rounded-lg text-[13px] font-medium leading-none text-sidebar-text transition hover:bg-white/[0.06] hover:text-sidebar-active ${collapsed ? "justify-center px-2" : "px-2.5"}`}
        onClick={() => {
          if (collapsed) {
            onExpand?.();
            setOpen(true);
            return;
          }
          setOpen((v) => !v);
        }}
      >
        {!collapsed ? <span>Şifrəni dəyiş</span> : <span>Ş</span>}
      </button>
      {open && !collapsed ? (
        <div className="mt-1 space-y-1.5 px-1 pb-1">
          <input className="h-8 w-full rounded-md bg-white/10 px-2 text-[12px] text-white placeholder:text-white/50" type="password" autoComplete="current-password" placeholder="İndiki şifrə" value={current} onChange={(e) => setCurrent(e.target.value)} />
          <input className="h-8 w-full rounded-md bg-white/10 px-2 text-[12px] text-white placeholder:text-white/50" type="password" autoComplete="new-password" placeholder="Yeni şifrə" value={next} onChange={(e) => setNext(e.target.value)} />
          <input className="h-8 w-full rounded-md bg-white/10 px-2 text-[12px] text-white placeholder:text-white/50" type="password" autoComplete="new-password" placeholder="Yeni şifrə təkrar" value={again} onChange={(e) => setAgain(e.target.value)} />
          <button type="button" className="h-8 w-full rounded-md bg-white/15 text-[12px] font-medium text-white" disabled={busy || !current || !next} onClick={() => void save()}>
            {busy ? "Yadda saxlanır…" : "Yadda saxla"}
          </button>
          {msg ? <p className="px-0.5 text-[11px] leading-snug text-white/80">{msg}</p> : null}
        </div>
      ) : null}
    </div>
  );
}
