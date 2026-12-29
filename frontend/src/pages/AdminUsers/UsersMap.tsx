import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../../api/client";
import { getRoleLabel } from "../../design/tokens";

type MapUser = { id: number; full_name: string; role: string; email: string };
type MapGroup = { key: string; kind: "area" | "course"; label: string; latitude: number; longitude: number; users: MapUser[] };
type MapData = { groups: MapGroup[]; unplaced: MapUser[] };

const ROLES = ["student", "manager", "operator", "teacher", "admin"];
const COLORS = { area: "#007aff", course: "#e5484d" };
const UNPLACED = "unplaced";

function bubble(g: MapGroup, active: boolean) {
  const size = Math.min(52, 32 + Math.round(Math.log2(g.users.length) * 4));
  return L.divIcon({
    className: "",
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
    html: `<div style="width:${size}px;height:${size}px;border-radius:${g.kind === "course" ? "10px" : "50%"};background:${COLORS[g.kind]};color:#fff;display:flex;align-items:center;justify-content:center;font:700 14px sans-serif;border:3px solid ${active ? "#1d1d1f" : "#fff"};box-shadow:0 2px 6px rgba(0,0,0,.35)">${g.users.length}</div>`,
  });
}

export default function UsersMap({ onOpenUser }: { onOpenUser: (id: number) => void }) {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["admin-users-map"],
    queryFn: async () => (await api.get<MapData>("/api/users/map")).data,
  });
  const [role, setRole] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const boxRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerRef = useRef<L.LayerGroup | null>(null);
  const fittedRef = useRef(false);

  const { groups, unplaced } = useMemo(() => {
    const keep = (list: MapUser[]) => (role ? list.filter((u) => u.role === role) : list);
    return {
      groups: (data?.groups ?? [])
        .map((g) => ({ ...g, users: keep(g.users) }))
        .filter((g) => g.users.length > 0)
        .sort((a, b) => b.users.length - a.users.length),
      unplaced: keep(data?.unplaced ?? []),
    };
  }, [data, role]);

  useEffect(() => {
    if (!boxRef.current) return;
    const map = L.map(boxRef.current).setView([40.3, 47.6], 7);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a>',
    }).addTo(map);
    layerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
      layerRef.current = null;
      fittedRef.current = false;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const layer = layerRef.current;
    if (!map || !layer) return;
    layer.clearLayers();
    for (const g of groups) {
      const tip = document.createElement("span");
      tip.textContent = g.label;
      L.marker([g.latitude, g.longitude], { icon: bubble(g, g.key === selected), title: g.label })
        .bindTooltip(tip)
        .on("click", () => setSelected(g.key))
        .addTo(layer);
    }
    if (!fittedRef.current && groups.length) {
      fittedRef.current = true;
      map.fitBounds(L.latLngBounds(groups.map((g) => [g.latitude, g.longitude])), { padding: [50, 50], maxZoom: 12 });
    }
  }, [groups, selected]);

  const current = groups.find((g) => g.key === selected);
  const shown = selected === UNPLACED && unplaced.length ? { label: "Yeri bilinmir", users: unplaced } : current;
  const placed = groups.reduce((n, g) => n + g.users.length, 0);

  function pick(g: MapGroup) {
    setSelected(g.key);
    mapRef.current?.setView([g.latitude, g.longitude], Math.max(mapRef.current.getZoom(), 12));
  }

  const rowClass = "flex min-h-11 w-full items-center gap-3 border-b border-black/5 px-4 py-2 text-left text-[14px] hover:bg-black/5";

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-4 text-[14px] text-[#6e6e73]">
        <select
          aria-label="Rol"
          className="min-h-11 rounded-[12px] bg-[#e8e8ed] px-3.5 text-[15px] text-[#1d1d1f]"
          value={role}
          onChange={(e) => {
            setRole(e.target.value);
            setSelected(null);
          }}
        >
          <option value="">Bütün rollar</option>
          {ROLES.map((r) => (
            <option key={r} value={r}>{getRoleLabel(r)}</option>
          ))}
        </select>
        <span><span style={{ color: COLORS.area }}>●</span> Qeydiyyat ərazisi</span>
        <span><span style={{ color: COLORS.course }}>■</span> Kursun yeri</span>
        <span>{isLoading ? "Yüklənir…" : isError ? "Xəritə yüklənmədi" : `Xəritədə: ${placed}`}</span>
      </div>
      <div className="grid gap-3 lg:grid-cols-[1fr_320px]">
        <div ref={boxRef} className="relative z-0 h-[420px] w-full overflow-hidden rounded-[16px] lg:h-[560px]" />
        <div className="max-h-[420px] overflow-y-auto rounded-[16px] bg-white shadow-sm lg:max-h-[560px]">
          {shown ? (
            <>
              <div className="sticky top-0 flex items-center justify-between gap-2 border-b border-black/5 bg-white px-4 py-3">
                <strong className="text-[15px] text-[#1d1d1f]">{shown.label} ({shown.users.length})</strong>
                <button type="button" className="text-[14px] font-medium text-[#007aff]" onClick={() => setSelected(null)}>Geri</button>
              </div>
              {shown.users.map((u) => (
                <button key={u.id} type="button" className={rowClass} onClick={() => onOpenUser(u.id)} title="Fəaliyyət jurnalı">
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-medium text-[#1d1d1f]">{u.full_name}</span>
                    <span className="block truncate text-[12px] text-[#6e6e73]">{u.email}</span>
                  </span>
                  <span className="text-[12px] text-[#6e6e73]">{getRoleLabel(u.role)}</span>
                </button>
              ))}
            </>
          ) : (
            <>
              {groups.map((g) => (
                <button key={g.key} type="button" className={rowClass} onClick={() => pick(g)}>
                  <span style={{ color: COLORS[g.kind] }}>{g.kind === "course" ? "■" : "●"}</span>
                  <span className="flex-1 text-[#1d1d1f]">{g.label}</span>
                  <strong>{g.users.length}</strong>
                </button>
              ))}
              {unplaced.length > 0 && (
                <button type="button" className={rowClass} onClick={() => setSelected(UNPLACED)}>
                  <span className="text-[#8e8e93]">○</span>
                  <span className="flex-1 text-[#6e6e73]">Yeri bilinmir</span>
                  <strong>{unplaced.length}</strong>
                </button>
              )}
              {data && !groups.length && !unplaced.length && (
                <p className="p-4 text-[14px] text-[#6e6e73]">İstifadəçi yoxdur</p>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
