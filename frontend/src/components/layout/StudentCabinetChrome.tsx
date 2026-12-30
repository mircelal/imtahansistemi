import { useQuery } from "@tanstack/react-query";
import { NavLink, useLocation } from "react-router-dom";
import { fetchUnreadCount } from "../../api/studentCabinet";
import { getPublicSettings } from "../../api/settings";
import { useAuthStore } from "../../store/authStore";

const tabs = [
  ["/", "Kabinet"],
  ["/imtahanlar", "İmtahanlar"],
  ["/onlayn", "Onlayn"],
  ["/yoxlama", "Yoxlama"],
  ["/xerite", "Xəritə"],
  ["/biletlerim", "Biletlər"],
  ["/neticelerim", "Nəticələr"],
] as const;

const drawer = [
  ["/", "Kabinet"],
  ["/imtahanlar", "İmtahanlar"],
  ["/kurs-imtahanlari", "Kurs imtahanları"],
  ["/xerite", "Xəritə"],
  ["/biletlerim", "Biletlər"],
  ["/neticelerim", "Nəticələr"],
  ["/sertifikatlar", "Sertifikatlar"],
  ["/profil", "Profil"],
  ["/bildirisler", "Bildirişlər"],
  ["/haqqinda", "Haqqında"],
  ["/bonuslar", "Bonuslar"],
  ["/movzular", "İmtahan mövzuları"],
  ["/beyin", "Ümumi beyin"],
  ["/beledci", "Necə işləyir?"],
] as const;

const navItems = drawer.slice(0, 7);
const accountItems = drawer.slice(7, 10);
const siteItems = drawer.slice(10);

export function studentTitle(path: string) {
  const hit = [...tabs, ...drawer].find(([to]) => to !== "/" && (path === to || path.startsWith(`${to}/`)));
  if (path === "/") return "Kabinet";
  if (path.startsWith("/elan/")) return "Elan";
  return hit?.[1] ?? "Kabinet";
}

export default function StudentCabinetChrome({
  open,
  onOpen,
  onClose,
  onLogout,
}: {
  open: boolean;
  onOpen: () => void;
  onClose: () => void;
  onLogout: () => void;
}) {
  const location = useLocation();
  const user = useAuthStore((s) => s.user);
  const unread = useQuery({ queryKey: ["student-unread"], queryFn: fetchUnreadCount });
  const settings = useQuery({ queryKey: ["settings", "public"], queryFn: getPublicSettings });
  const initial = (user?.full_name ?? "Ş").trim().charAt(0).toUpperCase();
  const b2c = Boolean(settings.data?.course_exam_b2c_sales_enabled);

  return (
    <>
      <header className="flex h-14 shrink-0 items-center gap-2 border-b border-[#e4eceb] bg-[#f4f7f6] px-3">
        <button type="button" aria-label="Menyu" onClick={onOpen} className="flex h-10 w-10 items-center justify-center rounded-xl text-[#14302e]">
          ☰
        </button>
        <p className="flex-1 text-[17px] font-bold text-[#14302e]">{studentTitle(location.pathname)}</p>
        <NavLink to="/bildirisler" aria-label="Bildirişlər" className="relative flex h-10 w-10 items-center justify-center text-lg">
          🔔
          {(unread.data ?? 0) > 0 ? (
            <span className="absolute right-1 top-1 rounded-full bg-[#b42318] px-1 text-[10px] font-bold text-white">{unread.data}</span>
          ) : null}
        </NavLink>
        <NavLink to="/profil" aria-label="Profil" className="flex h-8 w-8 items-center justify-center rounded-full bg-[#E6F3F2] text-sm font-bold text-[#0B5F5C]">
          {initial}
        </NavLink>
      </header>

      {open ? (
        <div className="fixed inset-0 z-40 bg-black/30" onClick={onClose}>
          <aside className="flex h-full w-[280px] flex-col bg-white p-4" onClick={(e) => e.stopPropagation()}>
            <p className="mb-1 text-[15px] font-extrabold text-[#0B5F5C]">{settings.data?.system_name ?? "Şagird kabineti"}</p>
            <p className="mb-3 truncate text-[13px] text-[#5c6b6a]">{user?.full_name}</p>
            <nav className="flex-1 space-y-4 overflow-y-auto">
              {[
                ["Naviqasiya", navItems.filter(([to]) => to !== "/kurs-imtahanlari" || b2c)],
                ["Hesab", accountItems],
                ["Sayt", siteItems],
              ].map(([title, items]) => (
                <div key={String(title)}>
                  <p className="mb-1 px-3 text-[12px] font-bold uppercase tracking-wide text-[#5c6b6a]">{title}</p>
                  {(items as readonly (readonly [string, string])[]).map(([to, label]) => (
                    <NavLink
                      key={to}
                      to={to}
                      end={to === "/"}
                      onClick={onClose}
                      className={({ isActive }) => `block rounded-xl px-3 py-2 text-[15px] ${isActive ? "bg-[#E6F3F2] font-bold text-[#0B5F5C]" : "text-[#14302e]"}`}
                    >
                      {label}
                    </NavLink>
                  ))}
                </div>
              ))}
            </nav>
            <button type="button" onClick={onLogout} className="mt-3 rounded-xl px-3 py-2 text-left text-[15px] font-semibold text-[#b42318]">
              Çıxış
            </button>
          </aside>
        </div>
      ) : null}

      <nav className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-7 border-t border-[#e4eceb] bg-white px-1 py-1">
        {tabs.map(([to, label]) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) => `rounded-lg px-0.5 py-1.5 text-center text-[10px] font-semibold leading-tight ${isActive ? "text-[#0B5F5C]" : "text-[#6b7c7b]"}`}
          >
            {label}
          </NavLink>
        ))}
      </nav>
    </>
  );
}
